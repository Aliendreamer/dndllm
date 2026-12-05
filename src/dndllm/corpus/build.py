"""Build the general corpus: plan → cursor → clean → validation slice → training shards.

Per source, under `<out_dir>/<source>/`:
- `plan.json`: the pinned revision, the seed and each stream's files in processing order.
  Written once, then only read, so the order never changes.
- `val-NNNNN.parquet`, `train-NNNNN.parquet`: shards, each written as `.tmp` then renamed.
- `state.json`: shards, cursors (next unread file/row per stream), drop counts. Rewritten after
  every shard, so a crash resumes from the last finished shard and replays exactly.
"""

from __future__ import annotations

import json
import os
import random
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from dndllm.corpus.clean import Drop, est_tokens, text_sha1
from dndllm.corpus.config import CorpusConfig, SourceConfig
from dndllm.corpus.fetch import Fetcher
from dndllm.corpus.sources import SOURCE_KINDS

PLAN, STATE = "plan.json", "state.json"
ESTIMATE_RULE = "characters / 4"
COLUMNS = ("id", "source", "text", "est_tokens", "sha1")


class BuildError(RuntimeError):
    """The build cannot go on as configured; the message says why."""


@dataclass
class SourceStatus:
    name: str
    target: int
    train_docs: int = 0
    train_tokens: int = 0
    val_docs: int = 0
    val_tokens: int = 0
    val_target: int = 0
    shards: int = 0
    drops: dict[str, int] = field(default_factory=dict)
    exhausted: bool = False

    @property
    def pending(self) -> bool:
        return self.train_tokens < self.target and not self.exhausted

    @property
    def val_short(self) -> bool:
        """The source ran out before its validation slice was full."""
        return self.exhausted and self.val_tokens < self.val_target


ShardCallback = Callable[[str, dict, SourceStatus], None]


def _write_atomic(path: Path, write: Callable[[Path], object]) -> None:
    tmp = path.with_name(path.name + ".tmp")
    write(tmp)
    os.replace(tmp, path)


def _write_json(path: Path, obj: dict) -> None:
    _write_atomic(path, lambda p: p.write_text(json.dumps(obj, indent=1) + "\n"))


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except ValueError as exc:
        raise BuildError(
            f"{path} is damaged ({exc}); restore it or delete that source's folder"
        ) from exc


def _status(src: SourceConfig, target: int, val_target: int, state: dict | None) -> SourceStatus:
    """Everything reported is derived from the saved state: one source of truth."""
    state = state or {"shards": [], "drops": {}, "exhausted": False, "val_target": val_target}

    def total(split: str, key: str) -> int:
        return sum(s[key] for s in state["shards"] if s["split"] == split)

    return SourceStatus(
        name=src.name, target=target,
        train_docs=total("train", "docs"), train_tokens=total("train", "tokens"),
        val_docs=total("val", "docs"), val_tokens=total("val", "tokens"),
        val_target=state["val_target"], shards=len(state["shards"]),
        drops=dict(state["drops"]), exhausted=state["exhausted"],
    )


def _settings(cfg: CorpusConfig, src: SourceConfig) -> dict:
    """Every config value that decides which documents land where, in what order."""
    return {
        "min_chars": cfg.min_chars,
        "weights": {name: stream.weight for name, stream in src.streams.items()},
        "death_year_cutoff": src.death_year_cutoff,
        "locc_prefixes": list(src.locc_prefixes),
    }


def _plan(cfg: CorpusConfig, src: SourceConfig, fetcher: Fetcher, src_dir: Path) -> dict:
    plan = _read_json(src_dir / PLAN)
    if plan is not None:
        for key, want in (("revision", src.revision), ("seed", cfg.seed)):
            if plan[key] != want:
                raise BuildError(
                    f"{src.name}: existing data was built with {key} {plan[key]}, config has "
                    f"{want}; the order would change. Restore it or use a new out_dir."
                )
        if set(plan["streams"]) != set(src.streams):
            raise BuildError(f"{src.name}: streams changed since the plan was made")
        for key, want in _settings(cfg, src).items():
            if plan["settings"][key] != want:
                raise BuildError(
                    f"{src.name}: {key} changed from {plan['settings'][key]} to {want}; existing "
                    "shards were built with the old value. Restore it or use a new out_dir."
                )
        return plan
    streams = {}
    for name, stream in src.streams.items():
        files = sorted(fetcher.list_files(src, stream))
        if not files:
            raise BuildError(f"{src.name}.{name}: no parquet files under {stream.path}")
        random.Random(f"{cfg.seed}:{src.name}:{name}").shuffle(files)
        streams[name] = files
    plan = {"source": src.name, "repo": src.repo, "revision": src.revision, "seed": cfg.seed,
            "settings": _settings(cfg, src), "streams": streams}
    _write_json(src_dir / PLAN, plan)
    return plan


def _records(src: SourceConfig, path: str, local: Path, start: int) -> Iterator[tuple[int, dict]]:
    """(row index, record) for every row from `start` on."""
    kind = SOURCE_KINDS[src.name]
    row = 0
    batches = pq.ParquetFile(local).iter_batches(
        batch_size=kind.batch_rows, columns=list(kind.columns)
    )
    for batch in batches:
        n = batch.num_rows
        if row + n > start:
            cols = batch.to_pydict()
            for i in range(max(0, start - row), n):
                yield row + i, kind.to_record(cols, i, path, row + i)
        row += n


class _Stream:
    """One ordered file list, read row by row from a cursor {file, row, tokens}."""

    def __init__(self, src: SourceConfig, files: list[str], cursor: dict, weight: float, fetcher):
        self.src, self.files, self.cursor, self.weight = src, files, cursor, weight
        self.fetcher = fetcher
        self._rows: Iterator[tuple[int, dict]] | None = None

    @property
    def exhausted(self) -> bool:
        return self.cursor["file"] >= len(self.files)

    def next(self) -> dict | None:
        """The next record, or None when this call used up the stream's last file."""
        while not self.exhausted:
            if self._rows is None:
                index = self.cursor["file"]
                local = self.fetcher.fetch(self.src, self.files[index])
                if index + 1 < len(self.files):
                    self.fetcher.prefetch(self.src, self.files[index + 1])
                self._rows = _records(self.src, self.files[index], local, self.cursor["row"])
            for row, record in self._rows:
                self.cursor["row"] = row + 1
                return record
            self.cursor.update(file=self.cursor["file"] + 1, row=0)
            self._rows = None
        return None


def _build_source(
    cfg: CorpusConfig, src: SourceConfig, fetcher: Fetcher, on_shard: ShardCallback | None
) -> SourceStatus:
    src_dir = cfg.out_dir / src.name
    src_dir.mkdir(parents=True, exist_ok=True)
    for orphan in src_dir.glob("*.tmp"):
        orphan.unlink()
    plan = _plan(cfg, src, fetcher, src_dir)
    target = cfg.source_target(src.name)
    state = _read_json(src_dir / STATE) or {
        "target": 0, "val_target": cfg.val_tokens, "shards": [], "drops": {}, "exhausted": False,
        "cursors": {name: {"file": 0, "row": 0, "tokens": 0} for name in plan["streams"]},
    }
    if target < state["target"]:
        raise BuildError(
            f"{src.name}: target {target:,} is below the {state['target']:,} already built; "
            "existing data is never truncated"
        )
    if state["val_target"] != cfg.val_tokens:
        raise BuildError(f"{src.name}: val_tokens changed; validation slices never change")
    state["target"] = target  # recorded even if the source runs out: a lower target stays refused

    kind = SOURCE_KINDS[src.name]
    done = _status(src, target, cfg.val_tokens, state)
    totals = {"val": done.val_tokens, "train": done.train_tokens}
    seen = {
        bytes.fromhex(h)
        for shard in state["shards"]
        for h in pq.read_table(src_dir / shard["name"], columns=["sha1"])["sha1"].to_pylist()
    }
    drops = state["drops"] = Counter(state["drops"])
    streams = [
        _Stream(src, files, state["cursors"][name], src.streams[name].weight, fetcher)
        for name, files in plan["streams"].items()
    ]
    buffer: dict[str, list] = {c: [] for c in COLUMNS}
    buffer_tokens = 0

    def flush(split: str) -> None:
        nonlocal buffer_tokens
        if not buffer["id"]:
            return
        name = f"{split}-{sum(s['split'] == split for s in state['shards']):05d}.parquet"
        table = pa.table(buffer)
        _write_atomic(src_dir / name, lambda p: pq.write_table(table, p, compression="zstd"))
        shard = {"name": name, "split": split, "docs": len(buffer["id"]), "tokens": buffer_tokens}
        state["shards"].append(shard)
        _write_json(src_dir / STATE, state)
        for column in buffer.values():
            column.clear()
        buffer_tokens = 0
        if on_shard:
            on_shard(src.name, shard, _status(src, target, cfg.val_tokens, state))

    while True:
        split = "val" if totals["val"] < cfg.val_tokens else "train"
        if split == "train" and totals["train"] >= target:
            flush("train")
            break
        live = [s for s in streams if not s.exhausted]
        if not live:
            flush(split)
            state["exhausted"] = True
            break
        stream = min(live, key=lambda s: s.cursor["tokens"] / s.weight)
        record = stream.next()
        if record is None:  # that stream's last file just ended
            continue
        text, drop = kind.clean(record, src)
        if drop is None and not text:
            drop = Drop.EMPTY
        elif drop is None and len(text) < cfg.min_chars:
            drop = Drop.TOO_SHORT
        if drop is None:
            digest = text_sha1(text)
            if digest in seen:
                drop = Drop.DUPLICATE
        if drop is not None:
            drops[drop.value] += 1
            continue
        seen.add(digest)
        tokens = est_tokens(text)
        stream.cursor["tokens"] += tokens
        for column, value in zip(
            COLUMNS, (record["id"], src.name, text, tokens, digest.hex()), strict=True
        ):
            buffer[column].append(value)
        buffer_tokens += tokens
        totals[split] += tokens
        # the val slice ends as one shard; train shards close at shard_tokens
        if split == "val":
            full = totals["val"] >= cfg.val_tokens
        else:
            full = buffer_tokens >= cfg.shard_tokens
        if full:
            flush(split)

    _write_json(src_dir / STATE, state)
    return _status(src, target, cfg.val_tokens, state)


def build_corpus(
    cfg: CorpusConfig,
    fetcher: Fetcher,
    sources: list[str] | None = None,
    on_shard: ShardCallback | None = None,
) -> dict[str, SourceStatus]:
    """Build (or extend, or resume) every selected source up to its share of the target."""
    names = sources or list(cfg.sources)
    unknown = set(names) - set(cfg.sources)
    if unknown:
        raise BuildError(f"unknown source(s): {', '.join(sorted(unknown))}")
    return {name: _build_source(cfg, cfg.sources[name], fetcher, on_shard) for name in names}


def corpus_status(cfg: CorpusConfig) -> dict[str, SourceStatus]:
    """What has been built so far; reads only the state files, never the network."""
    return {
        name: _status(
            src, cfg.source_target(name), cfg.val_tokens, _read_json(cfg.out_dir / name / STATE)
        )
        for name, src in cfg.sources.items()
    }

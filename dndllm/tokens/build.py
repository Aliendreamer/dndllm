"""Documents → per-source uint16 token files (design D7, D8).

One `.bin` per input parquet: every document's token IDs followed by one `<|endoftext|>`, in row
order, little-endian uint16. Each source folder has an `index.json` with the tokenizer's
fingerprint and, per finished file, its split, document and token counts and the input's size,
modification time and SHA-1. Files are written to `.tmp` then renamed, and listed in the index
only once complete, so an interrupted run resumes cleanly.
"""

from __future__ import annotations

import contextlib
import hashlib
import shutil
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from tokenizers import Tokenizer

from dndllm.io import write_atomic, write_json
from dndllm.tokenizer.config import TokenizerConfig
from dndllm.tokenizer.inputs import SPLITS, InputError, InputFile, check_text, input_files
from dndllm.tokenizer.train import (
    EOT,
    TOKENIZER_FILE,
    fingerprint,
    load_tokenizer,
    plain_text_markers,
)
from dndllm.tokens.index import FINGERPRINT, INDEX, MAX_VOCAB, read_index

DTYPE = np.dtype("<u2")
BATCH_CHARS = 8_000_000  # characters encoded per call: keeps memory flat on huge Gutenberg books
READ_ROWS = 128  # rows decoded per parquet read: 1024 Gutenberg books would be ~1 GB at once
RETOKENIZE = "re-tokenize with `dndllm tokens build --retokenize`"


class TokensError(RuntimeError):
    """Token files cannot be written or used as asked; the message says what to do."""


class MissingTokenizerError(TokensError):
    pass


def _text_batches(path: Path) -> Iterator[list[str]]:
    batch: list[str] = []
    chars = 0
    row = 0
    for record_batch in pq.ParquetFile(path).iter_batches(batch_size=READ_ROWS, columns=["text"]):
        for text in record_batch.column(0).to_pylist():
            batch.append(check_text(text, path, row))
            row += 1
            chars += len(text)
            if chars >= BATCH_CHARS:
                yield batch
                batch, chars = [], 0
    if batch:
        yield batch


def _encode(tok: Tokenizer, batch: list[str], eot: int) -> np.ndarray:
    """One uint16 array: each document's IDs followed by `eot`, filled in place (no int lists)."""
    encodings = tok.encode_batch(batch, add_special_tokens=False)
    out = np.empty(sum(len(e) for e in encodings) + len(encodings), dtype=DTYPE)
    pos = 0
    for enc in encodings:
        ids = enc.ids  # each `.ids` access builds a new Python list: read it once
        n = len(ids)
        out[pos : pos + n] = ids
        out[pos + n] = eot
        pos += n + 1
    return out


def tokenize_file(tok: Tokenizer, src: Path, out: Path) -> tuple[int, int]:
    """Write `src`'s documents as one token file at `out`; return (documents, tokens)."""
    plain_text_markers(tok)
    eot = tok.token_to_id(EOT)
    counts = [0, 0]

    def write(tmp: Path) -> None:
        with tmp.open("wb") as fh:
            for batch in _text_batches(src):
                ids = _encode(tok, batch, eot)
                ids.tofile(fh)
                counts[0] += len(batch)
                counts[1] += len(ids)

    write_atomic(out, write)
    return counts[0], counts[1]


def _stat(path: Path) -> dict:
    st = path.stat()
    return {"size": st.st_size, "mtime_ns": st.st_mtime_ns}


def _sha1(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha1").hexdigest()


def _unchanged(f: InputFile, recorded: dict) -> bool:
    """Same size and time → unchanged without reading; otherwise compare content hashes."""
    now = _stat(f.path)
    if all(now[k] == recorded[k] for k in ("size", "mtime_ns")):
        return True
    return now["size"] == recorded["size"] and _sha1(f.path) == recorded["sha1"]


def _bin_intact(path: Path, entry: dict) -> bool:
    return path.is_file() and path.stat().st_size == entry["tokens"] * DTYPE.itemsize


def _check_fingerprint(index: dict, source: str, ours: str) -> None:
    theirs = index[FINGERPRINT]
    if theirs != ours:
        raise TokensError(
            f"{source}: token files were made by tokenizer {theirs[:16]}, the current one is "
            f"{ours[:16]}; {RETOKENIZE}"
        )


def tokenize_source(
    cfg: TokenizerConfig,
    tok: Tokenizer,
    fp: str,
    files: list[InputFile],
    retokenize: bool = False,
    on_file: Callable[[dict], None] | None = None,
) -> list[dict]:
    """Tokenize one source's input files (all of the same source) into its token folder."""
    source = files[0].source
    folder = cfg.tokens_dir / source
    if retokenize and folder.exists():
        shutil.rmtree(folder)
    index = read_index(folder) or {FINGERPRINT: fp, "files": []}
    _check_fingerprint(index, source, fp)
    folder.mkdir(parents=True, exist_ok=True)
    for orphan in folder.glob("*.tmp"):
        orphan.unlink()
    done = {rec["name"]: rec for rec in index["files"]}
    results = []
    for f in files:
        name = f"{source}/{f.out_name}"
        entry = done.get(f.out_name)
        out = folder / f"{f.out_name}.bin"
        if entry is not None and not _bin_intact(out, entry):
            # Listed as done but missing or cut short on disk: drop the record and redo the file.
            index["files"].remove(entry)
            entry = None
        if entry is not None:
            if not _unchanged(f, entry["input"]):
                raise TokensError(
                    f"{name}: its input {f.path} changed since it was tokenized; {RETOKENIZE}"
                )
            counts = {k: entry[k] for k in ("split", "docs", "tokens")}
            result = {"file": name, "status": "done", **counts}
        else:
            started = time.monotonic()
            record = {**_stat(f.path), "sha1": _sha1(f.path)}
            docs, tokens = tokenize_file(tok, f.path, out)
            counts = {"split": f.split, "docs": docs, "tokens": tokens}
            index["files"].append({"name": f.out_name, **counts, "input": record})
            write_json(folder / INDEX, index)
            seconds = round(time.monotonic() - started, 1)
            result = {"file": name, "status": "tokenized", **counts, "seconds": seconds}
        results.append(result)
        if on_file:
            on_file(result)
    return results


def _current_tokenizer(cfg: TokenizerConfig) -> tuple[Tokenizer, str]:
    path = cfg.tokenizer_dir / TOKENIZER_FILE
    if not path.is_file():
        raise MissingTokenizerError(
            f"no tokenizer in {cfg.tokenizer_dir}: train it with `dndllm tokenizer train`"
        )
    tok = load_tokenizer(cfg.tokenizer_dir)
    if tok.get_vocab_size() > MAX_VOCAB:
        raise TokensError(
            f"the tokenizer has {tok.get_vocab_size():,} tokens, which does not fit uint16 "
            f"(max {MAX_VOCAB:,})"
        )
    return tok, fingerprint(path)


def tokenize_all(
    cfg: TokenizerConfig,
    sources: tuple[str, ...] | None = None,
    retokenize: bool = False,
    on_file: Callable[[dict], None] | None = None,
) -> list[dict]:
    """Tokenize every (or the given) source; return one result per input file."""
    tok, fp = _current_tokenizer(cfg)
    # List every source's inputs first, so a missing one fails before anything is written.
    inputs = [input_files(cfg, source) for source in sources or cfg.sources]
    results = []
    for files in inputs:
        results += tokenize_source(cfg, tok, fp, files, retokenize, on_file)
    return results


def open_tokens(tokens_dir: Path, source: str, split: str, tokenizer_dir: Path) -> list[np.memmap]:
    """Read-only memmaps of one source's token files for `split`, after the fingerprint check."""
    index = read_index(tokens_dir / source)
    if index is None:
        raise TokensError(f"{source}: no token files yet; run `dndllm tokens build`")
    _check_fingerprint(index, source, fingerprint(tokenizer_dir / TOKENIZER_FILE))
    files = []
    for rec in index["files"]:
        if rec["split"] == split and rec["tokens"]:
            path = tokens_dir / source / f"{rec['name']}.bin"
            if not _bin_intact(path, rec):
                raise TokensError(f"{path} is missing or cut short; run `dndllm tokens build`")
            files.append(np.memmap(path, dtype=DTYPE, mode="r"))
    return files


def _size(path: Path) -> int:
    """Bytes on disk; 0 for a file deleted by hand (`tokens build` redoes it)."""
    return path.stat().st_size if path.is_file() else 0


def token_status(cfg: TokenizerConfig) -> dict:
    """Per source and split: exact documents, tokens and bytes on disk; plus pending input files."""
    rows, pending, fingerprints = [], 0, {}
    for source in cfg.sources:
        index = read_index(cfg.tokens_dir / source) or {"files": []}
        if FINGERPRINT in index:
            fingerprints[source] = index[FINGERPRINT]
        names = {rec["name"] for rec in index["files"]}
        with contextlib.suppress(InputError):  # a source not built yet has nothing pending
            pending += sum(f.out_name not in names for f in input_files(cfg, source))
        for split in SPLITS:
            recs = [r for r in index["files"] if r["split"] == split]
            rows.append(
                {
                    "source": source,
                    "split": split,
                    "files": len(recs),
                    "docs": sum(r["docs"] for r in recs),
                    "tokens": sum(r["tokens"] for r in recs),
                    "bytes": sum(_size(cfg.tokens_dir / source / f"{r['name']}.bin") for r in recs),
                }
            )
    return {"rows": rows, "pending": pending, "fingerprints": fingerprints}

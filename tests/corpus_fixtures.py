"""Offline test data for the corpus builder: tiny parquet files for all three sources."""

from __future__ import annotations

import json
import random
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from dndllm.corpus.config import CorpusConfig, SourceConfig, StreamConfig, parse_config

WORDS = (
    "dragon", "sword", "tavern", "ranger", "cleric", "spell", "dungeon", "goblin", "castle",
    "river", "forest", "mountain", "wizard", "rogue", "paladin", "bard", "druid", "potion",
    "scroll", "shield", "arrow", "torch", "map", "gold", "coin", "king", "queen", "village",
    "storm", "night", "ancient", "temple", "ruin", "quest", "hero", "shadow", "light",
)


def _text(rng: random.Random, n_words: int) -> str:
    sentences = []
    while n_words > 0:
        k = min(n_words, rng.randint(6, 14))
        sentences.append(" ".join(rng.choice(WORDS) for _ in range(k)).capitalize() + ".")
        n_words -= k
    return " ".join(sentences)


def _write(path: Path, columns: dict[str, list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.table(columns), path)


def make_fixture_repo(root: Path) -> dict[str, dict[str, list[str]]]:
    """Write fixture parquet files under `root`; return {source: {stream_path: [files]}}."""
    rng = random.Random(42)
    layout: dict[str, dict[str, list[str]]] = {}

    # FineWeb-Edu: 3 files x 60 docs, plus one exact duplicate and one too-short doc.
    fw = []
    for f in range(3):
        texts = [_text(rng, rng.randint(90, 150)) for _ in range(60)]
        ids = [f"fw-{f}-{r}" for r in range(60)]
        if f == 1:
            texts[5] = texts[4]  # exact duplicate
            texts[6] = "too short"
        name = f"sample/10BT/{f:03d}_00000.parquet"
        _write(root / "fineweb_edu" / name, {"text": texts, "id": ids})
        fw.append(name)
    layout["fineweb_edu"] = {"sample/10BT": fw}

    # Cosmopedia: two streams, 2 files x 20 docs each (no id column).
    layout["cosmopedia"] = {}
    for stream in ("data/stories", "data/web"):
        files = []
        for f in range(2):
            name = f"{stream}/train-{f:05d}-of-00002.parquet"
            texts = [_text(rng, rng.randint(90, 150)) for _ in range(20)]
            _write(root / "cosmopedia" / name, {"text": texts, "prompt": ["p"] * 20})
            files.append(name)
        layout["cosmopedia"][stream] = files

    # Gutenberg: 2 files x 20 books; every third is non-fiction, every fifth has a modern author.
    gb = []
    book = 0
    for f in range(2):
        texts, metas = [], []
        for _ in range(20):
            book += 1
            locc = "QA" if book % 3 == 0 else "PR"
            authors = "Modern, Writer, 1930-2001" if book % 5 == 0 else "Old, Writer, 1800-1870"
            metas.append(json.dumps({"language": "en", "text_id": book, "title": f"Book {book}",
                                     "authors": authors, "subjects": "", "locc": locc,
                                     "bookshelves": ""}))
            body = "\n".join(_text(rng, 10) for _ in range(rng.randint(25, 35)))
            texts.append(f"*** START OF THE PROJECT GUTENBERG EBOOK {book} ***\n{body}\n"
                         f"*** END OF THE PROJECT GUTENBERG EBOOK {book} ***\nLicense text.")
        name = f"data/{f:03d}.parquet"
        _write(root / "gutenberg" / name, {"TEXT": texts, "SOURCE": ["gb"] * 20, "METADATA": metas})
        gb.append(name)
    layout["gutenberg"] = {"data": gb}
    return layout


class FixtureFetcher:
    """Serves the fixture files; records every fetch; can crash after N fetches."""

    def __init__(self, root: Path, layout: dict, crash_after: int | None = None):
        self.root, self.layout, self.crash_after = root, layout, crash_after
        self.fetched: list[tuple[str, str]] = []

    def list_files(self, source: SourceConfig, stream: StreamConfig) -> list[str]:
        return list(self.layout[source.name][stream.path])

    def fetch(self, source: SourceConfig, path: str) -> Path:
        if self.crash_after is not None and len(self.fetched) >= self.crash_after:
            raise RuntimeError("simulated crash")
        self.fetched.append((source.name, path))
        return self.root / source.name / path

    def prefetch(self, source: SourceConfig, path: str) -> None:
        pass

    def __enter__(self) -> FixtureFetcher:
        return self

    def __exit__(self, *exc) -> None:
        pass


def fixture_config_dict(out_dir: Path, target_tokens: int = 20_000) -> dict:
    """The fixture config in YAML shape: the schema is written down once, here."""
    return {
        "out_dir": str(out_dir), "target_tokens": target_tokens, "val_tokens": 1_000,
        "shard_tokens": 3_000, "seed": 7, "min_chars": 200,
        "sources": {
            "fineweb_edu": {"repo": "test/fineweb_edu", "revision": "0" * 40, "share": 0.7,
                            "streams": {"10BT": {"path": "sample/10BT", "weight": 1.0}}},
            "cosmopedia": {"repo": "test/cosmopedia", "revision": "0" * 40, "share": 0.2,
                           "streams": {"stories": {"path": "data/stories", "weight": 0.6},
                                       "web": {"path": "data/web", "weight": 0.4}}},
            "gutenberg": {"repo": "test/gutenberg", "revision": "0" * 40, "share": 0.1,
                          "streams": {"data": {"path": "data", "weight": 1.0}},
                          "death_year_cutoff": 1955, "locc_prefixes": ["PR", "PS", "PZ"]},
        },
    }


def fixture_config(out_dir: Path, target_tokens: int = 20_000) -> CorpusConfig:
    return parse_config(fixture_config_dict(out_dir, target_tokens))

import hashlib
import json

import pyarrow.parquet as pq
import pytest

from dndllm.dnd.build import BuildError, build_documents
from dndllm.dnd.config import parse_config
from tests.dnd_fixtures import config_dict, make_canonical_folder, make_large_folder


@pytest.fixture
def cfg(tmp_path):
    root, books = make_large_folder(tmp_path / "canonical", per_book=300)
    return parse_config(config_dict(root, tmp_path / "out", books=books))


def _books(cfg):
    return [{k: v for k, v in b.__dict__.items() if v} for b in cfg.books]


def _files(out):
    return {p.name: p.read_bytes() for p in sorted(out.iterdir())}


def test_outputs_are_written_and_validation_is_kept_apart(cfg):
    result = build_documents(cfg)
    train = pq.read_table(cfg.out_dir / "documents.parquet").to_pylist()
    val = pq.read_table(cfg.out_dir / "validation.parquet").to_pylist()
    holdout = json.loads((cfg.out_dir / "holdout.json").read_text())
    assert not {r["id"] for r in train} & {r["id"] for r in val}
    assert {r["holdout"] for r in train} == {"train", "quiz"}
    assert {r["holdout"] for r in val} == {"val"}
    assert all(holdout["assignments"][r["id"]] == r["holdout"] for r in train + val)
    assert holdout["seed"] == cfg.seed
    assert len(result.docs) == len(train) + len(val)
    assert {
        "id",
        "source",
        "text",
        "est_tokens",
        "sha1",
        "edition",
        "source_edition",
        "setting",
        "book_kind",
        "checks_failed",
        "holdout",
    } <= set(train[0])


def test_rebuild_is_byte_identical(cfg, tmp_path):
    build_documents(cfg)
    first = _files(cfg.out_dir)
    build_documents(cfg)
    assert _files(cfg.out_dir) == first
    fresh = parse_config(config_dict(cfg.source_dir, tmp_path / "fresh", books=_books(cfg)))
    build_documents(fresh)
    assert _files(tmp_path / "fresh") == first


def test_source_folder_is_untouched(tmp_path):
    root = make_canonical_folder(tmp_path / "canonical")
    cfg = parse_config(config_dict(root, tmp_path / "out"))

    def digest():
        return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(root.iterdir())}

    before = digest()
    build_documents(cfg)
    assert digest() == before


def test_changed_seed_or_fractions_are_refused(cfg):
    build_documents(cfg)
    for change in ({"seed": cfg.seed + 1}, {"val_fraction": 0.03}, {"quiz_fraction": 0.1}):
        data = config_dict(cfg.source_dir, cfg.out_dir, books=_books(cfg))
        data.update(change)
        with pytest.raises(BuildError, match="holdout.json"):
            build_documents(parse_config(data))


def test_damaged_holdout_file_is_a_clean_error(cfg):
    build_documents(cfg)
    (cfg.out_dir / "holdout.json").write_text("{ half")
    with pytest.raises(BuildError, match="holdout.json"):
        build_documents(cfg)

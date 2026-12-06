"""Per-source uint16 token files, index, guards, resume and loading (spec: token-shards)."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
import pytest

from dndllm.tokenizer.train import load_tokenizer, train_tokenizer
from dndllm.tokens import build as build_mod
from dndllm.tokens.build import (
    TokensError,
    open_tokens,
    token_status,
    tokenize_all,
    tokenize_file,
)
from tests.tokenizer_fixtures import VAL_MARK, make_config, make_data_tree, write_general_shard

SOURCES = ("fineweb_edu", "cosmopedia", "gutenberg", "dnd", "cosmere")
EOT = 0


@pytest.fixture
def cfg(tmp_path: Path):
    cfg = make_config(make_data_tree(tmp_path))
    train_tokenizer(cfg)
    return cfg


def _bins(cfg) -> dict[str, bytes]:
    return {
        str(p.relative_to(cfg.tokens_dir)): p.read_bytes()
        for p in cfg.tokens_dir.rglob("*")
        if p.is_file()
    }


def _docs(tokens: np.ndarray) -> list[list[int]]:
    ends = np.flatnonzero(tokens == EOT)
    starts = np.concatenate([[0], ends[:-1] + 1])
    return [tokens[s:e].tolist() for s, e in zip(starts, ends, strict=True)]


def test_file_decodes_back_to_documents_in_order(cfg, tmp_path: Path) -> None:
    tok = load_tokenizer(cfg.tokenizer_dir)
    src = cfg.domain_dirs["dnd"] / "documents.parquet"
    out = tmp_path / "out.bin"
    docs, tokens = tokenize_file(tok, src, out)
    data = np.fromfile(out, dtype="<u2")
    texts = pq.read_table(src)["text"].to_pylist()
    assert docs == len(texts) and tokens == len(data) and data[-1] == EOT
    assert [tok.decode(d) for d in _docs(data)] == [unicodedata.normalize("NFC", t) for t in texts]


def test_vocab_over_uint16_stops_before_writing(cfg, monkeypatch) -> None:
    monkeypatch.setattr(build_mod, "MAX_VOCAB", 100)
    with pytest.raises(TokensError, match="uint16"):
        tokenize_all(cfg)
    assert not cfg.tokens_dir.exists()


def test_splits_follow_source_data(cfg) -> None:
    tokenize_all(cfg)
    tok = load_tokenizer(cfg.tokenizer_dir)
    for source in SOURCES:
        for split in ("train", "val"):
            arrays = open_tokens(cfg.tokens_dir, source, split, cfg.tokenizer_dir)
            texts = [tok.decode(d) for a in arrays for d in _docs(np.asarray(a))]
            assert texts
            assert all((VAL_MARK in t) == (split == "val") for t in texts), (source, split)


def test_quiz_documents_are_in_dnd_train(cfg) -> None:
    tokenize_all(cfg)
    table = pq.read_table(cfg.domain_dirs["dnd"] / "documents.parquet")
    index = json.loads((cfg.tokens_dir / "dnd" / "index.json").read_text())
    train = next(f for f in index["files"] if f["split"] == "train")
    assert "quiz" in table["holdout"].to_pylist()
    assert train["docs"] == table.num_rows


def test_index_counts_match_files(cfg) -> None:
    tokenize_all(cfg)
    for source in SOURCES:
        index = json.loads((cfg.tokens_dir / source / "index.json").read_text())
        for f in index["files"]:
            data = np.fromfile(cfg.tokens_dir / source / f"{f['name']}.bin", dtype="<u2")
            assert f["tokens"] == len(data) and f["docs"] == int((data == EOT).sum())
            assert set(f["input"]) == {"size", "mtime_ns", "sha1"}


def test_rerun_rewrites_nothing(cfg) -> None:
    tokenize_all(cfg)
    before = {p: p.stat().st_mtime_ns for p in cfg.tokens_dir.rglob("*")}
    results = tokenize_all(cfg)
    assert all(r["status"] == "done" for r in results)
    assert {p: p.stat().st_mtime_ns for p in cfg.tokens_dir.rglob("*")} == before


def test_missing_or_short_token_file_is_redone(cfg) -> None:
    tokenize_all(cfg)
    before = _bins(cfg)
    folder = cfg.tokens_dir / "fineweb_edu"
    (folder / "train-00000.bin").unlink()
    with (folder / "val-00000.bin").open("r+b") as fh:
        fh.truncate(4)
    results = {r["file"]: r["status"] for r in tokenize_all(cfg)}
    assert results["fineweb_edu/train-00000"] == "tokenized"
    assert results["fineweb_edu/val-00000"] == "tokenized"
    assert results["dnd/train-00000"] == "done"
    after = _bins(cfg)
    index = "fineweb_edu/index.json"
    assert {k: v for k, v in after.items() if k != index} == {
        k: v for k, v in before.items() if k != index
    }
    # Redone files are re-listed at the end; the records themselves are unchanged.
    by_name = lambda raw: {r["name"]: r for r in json.loads(raw)["files"]}  # noqa: E731
    assert by_name(after[index]) == by_name(before[index])


def test_touched_but_unchanged_input_counts_as_done(cfg) -> None:
    tokenize_all(cfg)
    src = cfg.domain_dirs["dnd"] / "documents.parquet"
    src.write_bytes(src.read_bytes())  # new modification time, same content
    results = tokenize_all(cfg)
    assert all(r["status"] == "done" for r in results)


def test_new_corpus_shard_is_appended(cfg) -> None:
    tokenize_all(cfg)
    before = _bins(cfg)
    write_general_shard(cfg.corpus_dir.parent, "fineweb_edu", "train-00002", 20, seed=99)
    results = tokenize_all(cfg)
    assert [r["file"] for r in results if r["status"] == "tokenized"] == ["fineweb_edu/train-00002"]
    after = _bins(cfg)
    for name, data in before.items():
        if not name.endswith("index.json"):
            assert after[name] == data
    index = json.loads((cfg.tokens_dir / "fineweb_edu" / "index.json").read_text())
    assert index["files"][-1]["name"] == "train-00002"


def test_other_tokenizer_is_refused(cfg) -> None:
    tokenize_all(cfg)
    other = make_config(cfg.corpus_dir.parent, seed=999, vocab_size=280)
    train_tokenizer(other, force=True)
    with pytest.raises(TokensError, match="fineweb_edu"):
        tokenize_all(cfg)
    with pytest.raises(TokensError, match="dnd"):
        open_tokens(cfg.tokens_dir, "dnd", "train", cfg.tokenizer_dir)
    tokenize_all(cfg, retokenize=True)
    assert open_tokens(cfg.tokens_dir, "dnd", "train", cfg.tokenizer_dir)


def test_changed_input_is_refused(cfg) -> None:
    tokenize_all(cfg)
    write_general_shard(cfg.corpus_dir.parent, "gutenberg", "train-00000", 5, seed=5)
    with pytest.raises(TokensError, match="gutenberg"):
        tokenize_all(cfg)
    tokenize_all(cfg, retokenize=True)


def test_resume_is_byte_identical(cfg, tmp_path: Path, monkeypatch) -> None:
    tokenize_all(cfg)
    clean = _bins(cfg)
    import shutil

    shutil.rmtree(cfg.tokens_dir)
    real = build_mod.tokenize_file
    calls = {"n": 0}

    def crashing(tok, src, out, **kw):
        calls["n"] += 1
        if calls["n"] == 2:
            out.with_name(out.name + ".tmp").write_bytes(b"half")
            raise KeyboardInterrupt
        return real(tok, src, out, **kw)

    monkeypatch.setattr(build_mod, "tokenize_file", crashing)
    with pytest.raises(KeyboardInterrupt):
        tokenize_all(cfg)
    monkeypatch.setattr(build_mod, "tokenize_file", real)
    tokenize_all(cfg)
    assert _bins(cfg) == clean
    assert not list(cfg.tokens_dir.rglob("*.tmp"))


def test_open_tokens_counts(cfg) -> None:
    tokenize_all(cfg)
    index = json.loads((cfg.tokens_dir / "cosmopedia" / "index.json").read_text())
    arrays = open_tokens(cfg.tokens_dir, "cosmopedia", "train", cfg.tokenizer_dir)
    assert [len(a) for a in arrays] == [
        f["tokens"] for f in index["files"] if f["split"] == "train"
    ]
    assert all(a.dtype == np.dtype("<u2") and not a.flags.writeable for a in arrays)


def test_status_before_and_after(cfg) -> None:
    before = token_status(cfg)
    assert all(r["docs"] == 0 and r["tokens"] == 0 for r in before["rows"])
    assert before["pending"] > 0
    tokenize_all(cfg)
    after = token_status(cfg)
    assert after["pending"] == 0
    rows = {(r["source"], r["split"]): r for r in after["rows"]}
    assert set(rows) == {(s, sp) for s in SOURCES for sp in ("train", "val")}
    assert rows[("dnd", "train")]["docs"] == 30 and rows[("dnd", "train")]["bytes"] > 0


def test_literal_marker_text_stays_plain_text(cfg, tmp_path: Path) -> None:
    import pyarrow as pa

    texts = ["a chat log: <|im_start|>user hi<|im_end|>", "ends with <|endoftext|> literally"]
    src = tmp_path / "markers.parquet"
    pq.write_table(pa.table({"text": texts}), src)
    tok = load_tokenizer(cfg.tokenizer_dir)
    out = tmp_path / "markers.bin"
    tokenize_file(tok, src, out)
    data = np.fromfile(out, dtype="<u2")
    assert int((data == EOT).sum()) == len(texts)  # exactly one end marker per document
    assert not np.isin(data, [1, 2]).any()  # no chat markers from document text
    assert [tok.decode(d) for d in _docs(data)] == texts


def test_null_text_row_is_a_clear_error(cfg) -> None:
    import pyarrow as pa

    from dndllm.tokenizer.inputs import InputError

    src = cfg.domain_dirs["cosmere"] / "documents.parquet"
    pq.write_table(pa.table({"id": ["a", "b"], "text": ["fine", None]}), src)
    with pytest.raises(InputError, match=r"documents.parquet.*row 1"):
        tokenize_all(cfg)


def test_status_survives_a_deleted_token_file(cfg) -> None:
    tokenize_all(cfg)
    (cfg.tokens_dir / "dnd" / "train-00000.bin").unlink()
    rows = token_status(cfg)["rows"]
    assert next(r for r in rows if (r["source"], r["split"]) == ("dnd", "train"))["bytes"] == 0


def _with_5etools(cfg):
    """The same config plus a `dnd_5etools` domain source (a copy of the D&D fixture documents)."""
    import shutil
    from dataclasses import replace

    folder = cfg.domain_dirs["dnd"].parent / "dnd_5etools"
    shutil.copytree(cfg.domain_dirs["dnd"], folder)
    return replace(cfg, domain_dirs={**cfg.domain_dirs, "dnd_5etools": folder})


def test_5etools_source_splits(cfg) -> None:
    from dndllm.tokenizer.inputs import input_files

    files = {(f.split, f.path.name) for f in input_files(_with_5etools(cfg), "dnd_5etools")}
    assert files == {("train", "documents.parquet"), ("val", "validation.parquet")}


def test_missing_5etools_input_names_its_build_command(cfg) -> None:
    from dataclasses import replace

    from dndllm.tokenizer.inputs import InputError, input_files

    empty = cfg.domain_dirs["dnd"].parent / "nothing"
    cfg = replace(cfg, domain_dirs={**cfg.domain_dirs, "dnd_5etools": empty})
    with pytest.raises(InputError, match="dndllm 5etools build"):
        input_files(cfg, "dnd_5etools")


def test_new_source_alone_leaves_the_others_untouched(cfg) -> None:
    tokenize_all(cfg)
    before = _bins(cfg)
    cfg = _with_5etools(cfg)
    results = tokenize_all(cfg, sources=("dnd_5etools",))
    assert {r["file"] for r in results} == {"dnd_5etools/train-00000", "dnd_5etools/val-00000"}
    after = _bins(cfg)
    assert {k: v for k, v in after.items() if not k.startswith("dnd_5etools/")} == before
    index = json.loads(after["dnd_5etools/index.json"])
    assert (
        index["tokenizer_fingerprint"]
        == json.loads(before["dnd/index.json"])["tokenizer_fingerprint"]
    )

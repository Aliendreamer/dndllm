"""The tokenizer's training sample: shares, domain weight, no validation text, reproducible."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from dndllm.tokenizer.inputs import InputError, input_files
from dndllm.tokenizer.sample import iter_sample
from tests.tokenizer_fixtures import VAL_MARK, cfg_fixture, make_config, make_data_tree  # noqa: F401  (cfg_fixture provides the `cfg` fixture)

DOMAIN = {"dnd", "cosmere"}


def _chars(cfg, weight=None) -> Counter:
    counts: Counter = Counter()
    for source, text in iter_sample(cfg, weight):
        counts[source] += len(text)
    return counts


def test_domain_and_general_shares(cfg) -> None:
    counts = _chars(cfg)
    total = sum(counts.values())
    domain = sum(counts[s] for s in DOMAIN)
    assert domain / total == pytest.approx(0.10, abs=0.01)
    general = total - domain
    for source, share in cfg.general_shares.items():
        assert counts[source] / general == pytest.approx(share, abs=0.01)


def test_domain_repeats_when_budget_exceeds_documents(cfg) -> None:
    counts = _chars(cfg, weight=0.5)  # 10,000 domain chars from 4,500 chars of documents
    total = sum(counts.values())
    assert sum(counts[s] for s in DOMAIN) / total == pytest.approx(0.5, abs=0.01)


def test_zero_weight_has_no_domain_text(cfg) -> None:
    counts = _chars(cfg, weight=0.0)
    assert not DOMAIN & set(counts)


def test_no_validation_text(cfg) -> None:
    assert all(VAL_MARK not in text for _, text in iter_sample(cfg, weight=0.5))


def test_same_seed_same_sample(cfg) -> None:
    assert list(iter_sample(cfg)) == list(iter_sample(cfg))


def test_other_seed_other_sample(tmp_path: Path) -> None:
    root = make_data_tree(tmp_path)
    a = list(iter_sample(make_config(root, seed=1)))
    b = list(iter_sample(make_config(root, seed=2)))
    assert a != b


def test_missing_corpus_source_names_source_and_command(tmp_path: Path) -> None:
    root = make_data_tree(tmp_path)
    for f in (root / "corpus" / "cosmopedia").glob("train-*.parquet"):
        f.unlink()
    with pytest.raises(InputError, match=r"cosmopedia.*dndllm corpus build"):
        list(iter_sample(make_config(root)))


def test_missing_domain_source_names_source_and_command(tmp_path: Path) -> None:
    root = make_data_tree(tmp_path)
    (root / "cosmere" / "documents.parquet").unlink()
    with pytest.raises(InputError, match=r"cosmere.*dndllm cosmere build"):
        list(iter_sample(make_config(root)))


def test_input_files_map_splits(cfg) -> None:
    dnd = {(f.split, f.out_name, f.path.name) for f in input_files(cfg, "dnd")}
    assert dnd == {
        ("train", "train-00000", "documents.parquet"),
        ("val", "val-00000", "validation.parquet"),
    }
    fw = [(f.split, f.out_name) for f in input_files(cfg, "fineweb_edu")]
    assert fw == [("train", "train-00000"), ("train", "train-00001"), ("val", "val-00000")]


def test_empty_domain_texts_do_not_hang(cfg) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    for folder in cfg.domain_dirs.values():
        pq.write_table(pa.table({"text": ["", ""]}), folder / "documents.parquet")
    counts = _chars(cfg, weight=0.1)  # would loop forever if empty texts were cycled
    assert not DOMAIN & set(counts)


def test_filled_budget_reads_no_more_shards(cfg, monkeypatch) -> None:
    from dndllm.tokenizer import sample

    read = []
    real = sample.read_texts
    monkeypatch.setattr(sample, "read_texts", lambda p: read.append(p) or real(p))
    list(iter_sample(cfg, weight=0.5))
    general = {p for name in cfg.general_shares for p in sample.train_files(cfg, name)}
    # Each general source stops reading once its budget is met, so not every shard is opened.
    assert len(general & set(read)) < len(general)

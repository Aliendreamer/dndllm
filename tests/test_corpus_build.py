import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest

import dndllm.corpus.build as build_module
from dndllm.corpus.build import BuildError, build_corpus, corpus_status
from dndllm.corpus.config import parse_config
from dndllm.corpus.report import format_status
from tests.corpus_fixtures import (
    FixtureFetcher,
    fixture_config,
    fixture_config_dict,
    make_fixture_repo,
)

SOURCES = ("fineweb_edu", "cosmopedia", "gutenberg")


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    root = tmp_path_factory.mktemp("hub")
    return root, make_fixture_repo(root)


def _build(repo, out: Path, target: int = 20_000, **kw):
    root, layout = repo
    fetcher = FixtureFetcher(root, layout, **kw)
    cfg = fixture_config(out, target)
    return cfg, fetcher, build_corpus(cfg, fetcher)


def _rows(out: Path, source: str, split: str) -> list[dict]:
    rows = []
    for shard in sorted((out / source).glob(f"{split}-*.parquet")):
        rows += pq.read_table(shard).to_pylist()
    return rows


def _files(out: Path) -> dict[str, bytes]:
    return {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*.parquet"))}


def test_build_follows_the_configured_mix(repo, tmp_path):
    cfg, _, result = _build(repo, tmp_path)
    for name in SOURCES:
        train = sum(r["est_tokens"] for r in _rows(tmp_path, name, "train"))
        target = cfg.source_target(name)
        assert target <= train <= target + 0.02 * cfg.target_tokens, name
        assert result[name].train_tokens == train
        assert not result[name].pending


def test_validation_slice_comes_first_and_is_disjoint(repo, tmp_path):
    cfg, _, _ = _build(repo, tmp_path)
    for name in SOURCES:
        val, train = _rows(tmp_path, name, "val"), _rows(tmp_path, name, "train")
        assert cfg.val_tokens <= sum(r["est_tokens"] for r in val)
        assert not {r["id"] for r in val} & {r["id"] for r in train}
        assert not {r["sha1"] for r in val} & {r["sha1"] for r in train}


def test_documents_are_traceable_and_clean(repo, tmp_path):
    _build(repo, tmp_path)
    rows = _rows(tmp_path, "fineweb_edu", "train") + _rows(tmp_path, "gutenberg", "train")
    assert all(r["source"] in SOURCES and r["id"] for r in rows)
    assert all(len(r["text"]) >= 200 for r in rows)
    assert all("PROJECT GUTENBERG" not in r["text"] for r in rows)


def test_drops_are_counted_by_reason(repo, tmp_path):
    _, _, result = _build(repo, tmp_path, target=60_000)  # reaches the planted bad docs
    assert result["fineweb_edu"].drops.get("duplicate") == 1
    assert result["fineweb_edu"].drops.get("too_short") == 1
    assert result["gutenberg"].drops.get("not_fiction", 0) > 0
    assert result["gutenberg"].drops.get("author_not_public_domain", 0) > 0


def test_gutenberg_keeps_only_public_domain_fiction(repo, tmp_path):
    _build(repo, tmp_path)
    ids = [int(r["id"].split(":")[1]) for r in _rows(tmp_path, "gutenberg", "train")]
    assert ids and all(i % 3 and i % 5 for i in ids)


def test_rebuild_is_byte_identical(repo, tmp_path):
    _build(repo, tmp_path / "a")
    _build(repo, tmp_path / "b")
    assert _files(tmp_path / "a") == _files(tmp_path / "b")


def test_plan_is_recorded_and_reused(repo, tmp_path):
    root, layout = repo
    _build(repo, tmp_path)
    plan = json.loads((tmp_path / "cosmopedia" / "plan.json").read_text())
    assert sorted(plan["streams"]["stories"]) == sorted(layout["cosmopedia"]["data/stories"])
    reversed_layout = {s: {k: v[::-1] for k, v in st.items()} for s, st in layout.items()}
    cfg = fixture_config(tmp_path, 30_000)
    build_corpus(cfg, FixtureFetcher(root, reversed_layout))
    assert json.loads((tmp_path / "cosmopedia" / "plan.json").read_text()) == plan


def test_extension_appends_only(repo, tmp_path):
    root, layout = repo
    _build(repo, tmp_path, target=20_000)
    before = _files(tmp_path)
    fetched_before = {n: json.loads((tmp_path / n / "state.json").read_text())["cursors"]
                      for n in SOURCES}
    fetcher = FixtureFetcher(root, layout)
    result = build_corpus(fixture_config(tmp_path, 30_000), fetcher)
    after = _files(tmp_path)
    assert all(after[k] == v for k, v in before.items())  # old shards and val untouched
    assert len(after) > len(before)
    assert all(not r.pending for r in result.values())
    for name, path in fetcher.fetched:  # files fully read before are not fetched again
        plan = json.loads((tmp_path / name / "plan.json").read_text())
        for stream, cursor in fetched_before[name].items():
            assert path not in plan["streams"][stream][: cursor["file"]]


def test_extension_equals_a_direct_build(repo, tmp_path):
    _build(repo, tmp_path / "staged", target=20_000)
    _build(repo, tmp_path / "staged", target=30_000)
    _build(repo, tmp_path / "direct", target=30_000)
    staged, direct = tmp_path / "staged", tmp_path / "direct"
    for name in SOURCES:
        assert _rows(staged, name, "val") == _rows(direct, name, "val")
        assert [r["id"] for r in _rows(staged, name, "train")] == \
               [r["id"] for r in _rows(direct, name, "train")]


def test_lowering_the_target_is_refused(repo, tmp_path):
    _build(repo, tmp_path, target=20_000)
    with pytest.raises(BuildError, match="never truncated"):
        _build(repo, tmp_path, target=10_000)


def test_changed_revision_is_refused(repo, tmp_path):
    root, layout = repo
    _build(repo, tmp_path)
    cfg = fixture_config(tmp_path)
    src = cfg.sources["gutenberg"]
    from dataclasses import replace
    cfg = replace(cfg, sources=cfg.sources | {"gutenberg": replace(src, revision="1" * 40)})
    with pytest.raises(BuildError, match="revision"):
        build_corpus(cfg, FixtureFetcher(root, layout))


def test_interrupted_build_resumes_to_identical_output(repo, tmp_path):
    root, layout = repo
    with pytest.raises(RuntimeError, match="simulated crash"):
        _build(repo, tmp_path / "crashed", crash_after=1)  # dies mid-shard in fineweb
    orphan = tmp_path / "crashed" / "fineweb_edu" / "train-00099.parquet.tmp"
    orphan.write_bytes(b"half a shard")
    build_corpus(fixture_config(tmp_path / "crashed"), FixtureFetcher(root, layout))
    assert not orphan.exists()
    _build(repo, tmp_path / "clean")
    assert _files(tmp_path / "crashed") == _files(tmp_path / "clean")


def test_status_before_and_after_build(repo, tmp_path):
    cfg = fixture_config(tmp_path)
    before = corpus_status(cfg)
    assert all(s.train_tokens == 0 and s.pending for s in before.values())
    _build(repo, tmp_path)
    after = corpus_status(cfg)
    assert all(not s.pending and s.train_tokens >= cfg.source_target(n) for n, s in after.items())
    assert after["fineweb_edu"].val_docs > 0


def test_lowering_the_target_is_refused_after_a_source_ran_out(repo, tmp_path):
    _build(repo, tmp_path, target=10_000_000)  # far more than the fixtures hold
    assert corpus_status(fixture_config(tmp_path, 10_000_000))["gutenberg"].exhausted
    with pytest.raises(BuildError, match="never truncated"):
        _build(repo, tmp_path, target=5_000_000)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.__setitem__("min_chars", 300),
        lambda d: d["sources"]["gutenberg"].__setitem__("death_year_cutoff", 1900),
        lambda d: d["sources"]["gutenberg"].__setitem__("locc_prefixes", ["PR"]),
        lambda d: d["sources"]["cosmopedia"]["streams"]["web"].__setitem__("weight", 0.9),
    ],
)
def test_settings_that_change_the_output_are_refused(repo, tmp_path, change):
    root, layout = repo
    _build(repo, tmp_path)
    data = fixture_config_dict(tmp_path)
    change(data)
    with pytest.raises(BuildError, match="changed"):
        build_corpus(parse_config(data), FixtureFetcher(root, layout))


def test_a_validation_slice_the_source_cannot_fill_is_reported(repo, tmp_path):
    root, layout = repo
    data = fixture_config_dict(tmp_path)
    data["val_tokens"] = 10_000_000
    result = build_corpus(parse_config(data), FixtureFetcher(root, layout), sources=["gutenberg"])
    assert result["gutenberg"].val_short
    assert "validation slice" in format_status(result)


def test_crash_after_a_shard_file_but_before_its_state_resumes_identically(
    repo, tmp_path, monkeypatch
):
    root, layout = repo
    real = build_module._write_json
    calls = {"n": 0}

    def dies_on_third_state_write(path, obj):
        if path.name == "state.json":
            calls["n"] += 1
            if calls["n"] == 3:
                raise RuntimeError("power cut")
        real(path, obj)

    monkeypatch.setattr(build_module, "_write_json", dies_on_third_state_write)
    with pytest.raises(RuntimeError, match="power cut"):
        build_corpus(fixture_config(tmp_path / "crashed"), FixtureFetcher(root, layout))
    monkeypatch.setattr(build_module, "_write_json", real)
    build_corpus(fixture_config(tmp_path / "crashed"), FixtureFetcher(root, layout))
    _build(repo, tmp_path / "clean")
    assert _files(tmp_path / "crashed") == _files(tmp_path / "clean")


def test_status_never_touches_the_network(repo, tmp_path, monkeypatch):
    import huggingface_hub

    def no_network(*a, **kw):
        raise AssertionError("status used the network")

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", no_network)
    monkeypatch.setattr(huggingface_hub, "HfApi", no_network)
    _build(repo, tmp_path)
    assert not any(s.pending for s in corpus_status(fixture_config(tmp_path)).values())

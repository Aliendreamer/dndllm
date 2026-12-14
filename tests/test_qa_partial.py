"""Partial pairs: templates plus stored replies, without the model (spec qa-pairs: Partial pairs
without the model; stage3-instruction-tuning design D1)."""

import pyarrow.parquet as pq
import pytest

from dndllm.cli import main
from dndllm.qa.build import (
    CACHE_FILE,
    PARTIAL_FILE,
    QUIZ_FILE,
    QUIZ_PARTIAL_FILE,
    TRAIN_FILE,
    build_pairs,
    partial_pairs,
)
from dndllm.qa.client import ModelError
from dndllm.qa.config import load_config
from tests.qa_fixtures import write_setup
from tests.test_qa_build import FakeClient


@pytest.fixture
def cfg(tmp_path):
    return load_config(write_setup(tmp_path))


def _read(cfg, name):
    return pq.read_table(cfg.out_dir / name).to_pylist()


def test_with_every_reply_stored_it_equals_the_full_builds_training_pairs(cfg):
    build_pairs(cfg, FakeClient())
    result = partial_pairs(cfg)
    assert _read(cfg, PARTIAL_FILE) == _read(cfg, TRAIN_FILE)
    assert result.stats["documents from storage"] > 0
    assert result.stats["documents without a reply"] == 0


def test_documents_without_a_stored_reply_get_template_pairs_only(cfg):
    with pytest.raises(ModelError):
        build_pairs(cfg, FakeClient(fail_after=2))  # two replies stored
    result = partial_pairs(cfg)
    pairs = _read(cfg, PARTIAL_FILE)
    llm_docs = {p["doc_id"] for p in pairs if p["origin"] == "llm"}
    assert 1 <= len(llm_docs) <= 2
    assert result.stats["documents from storage"] == len(llm_docs)  # a quiz document may be one
    assert all(p["origin"] == "template" for p in pairs if p["doc_id"] not in llm_docs)
    assert {p["doc_id"] for p in pairs} - llm_docs  # template-only documents are there
    assert result.stats["documents without a reply"] >= 1


def test_quiz_and_validation_documents_give_no_training_pairs_and_no_full_test_file(cfg):
    build_pairs(cfg, FakeClient())
    (cfg.out_dir / QUIZ_FILE).unlink()
    partial_pairs(cfg)
    pairs = _read(cfg, PARTIAL_FILE)
    assert {p["set"] for p in pairs} == {"train"}
    assert not {"phb.frost", "vh.tower", "xphb.campfire", "alpha.secret"} & {
        p["doc_id"] for p in pairs
    }
    assert not (cfg.out_dir / QUIZ_FILE).exists()


def test_quiz_documents_template_pairs_go_to_the_partial_quiz_file(cfg):
    build_pairs(cfg, FakeClient())  # replies stored for every document, quiz ones too
    full_quiz = [p for p in _read(cfg, QUIZ_FILE) if p["origin"] == "template"]
    result = partial_pairs(cfg)
    quiz = _read(cfg, QUIZ_PARTIAL_FILE)
    assert quiz and quiz == full_quiz  # template pairs only, the same as the full build's
    assert {p["set"] for p in quiz} == {"quiz"}
    assert not {p["doc_id"] for p in quiz} & {p["doc_id"] for p in _read(cfg, PARTIAL_FILE)}
    assert sum(p["set"] == "quiz" for p in result.pairs) == len(quiz)


def test_stored_replies_and_full_build_files_are_left_as_they_are(cfg):
    with pytest.raises(ModelError):
        build_pairs(cfg, FakeClient(fail_after=3))
    build_pairs(cfg, FakeClient())  # full files now exist
    files = (CACHE_FILE, TRAIN_FILE, QUIZ_FILE)
    before = [(cfg.out_dir / n).read_bytes() for n in files]
    (cfg.out_dir / CACHE_FILE).write_bytes(before[0][: before[0].index(b"\n") + 1])  # one reply
    before[0] = (cfg.out_dir / CACHE_FILE).read_bytes()
    partial_pairs(cfg)
    assert [(cfg.out_dir / n).read_bytes() for n in files] == before


def test_no_model_and_no_trace_is_needed(cfg, monkeypatch):
    import dndllm.qa.build as build
    import dndllm.qa.tracing as tracing

    def no_trace(*args, **kwargs):
        raise AssertionError("traced")

    monkeypatch.setattr(tracing, "span", no_trace)
    monkeypatch.setattr(build, "model_reply", no_trace)
    result = partial_pairs(cfg)  # nothing stored, no client at all
    assert result.stats["documents without a reply"] > 0
    assert all(p["origin"] == "template" for p in result.pairs)


def test_cli_partial_prints_its_report_without_the_model(tmp_path, capsys, monkeypatch):
    import dndllm.qa.client as client

    def no_model(*args, **kwargs):
        raise AssertionError("the model client was made")

    monkeypatch.setattr(client, "OllamaClient", no_model)
    config = write_setup(tmp_path)
    assert main(["qa", "partial", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "dndllm qa partial" in out and "without a reply" in out and "quiz pairs" in out
    assert (tmp_path / "qa" / PARTIAL_FILE).exists()
    assert not (tmp_path / "qa" / TRAIN_FILE).exists()

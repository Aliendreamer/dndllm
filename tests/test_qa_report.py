from dndllm.qa.build import build_pairs
from dndllm.qa.config import load_config
from dndllm.qa.report import format_build
from tests.qa_fixtures import write_setup
from tests.test_qa_build import FakeClient


def test_report_shows_counts_drops_and_speed(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    result = build_pairs(cfg, FakeClient())
    text = format_build(result, str(cfg.out_dir))
    n = len(result.pairs)
    quiz = sum(p["set"] == "quiz" for p in result.pairs)
    assert f"pairs {n:,}: train {n - quiz:,}, quiz {quiz:,} (test only)" in text
    assert "by system: D&D 5e (2024)" in text and "Cosmere" in text
    assert "by origin: template" in text and "llm" in text
    assert "by style: stat" in text and "explain" in text
    assert "template pairs by field: Monster.ac 2, Monster.alignment 2, Monster.cr 2" in text
    assert "dropped: unsupported fact 10" in text
    assert "documents: asked 10, from storage 0, without an entity 1" in text
    assert "by book kind: core" in text and "adventure" in text and "setting" in text
    assert "speed: 100 output tokens/s" in text
    assert "by book:" in text and "Alpha Handbook" in text


def test_report_after_a_build_from_storage(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    build_pairs(cfg, FakeClient())
    text = format_build(build_pairs(cfg, FakeClient()), str(cfg.out_dir))
    assert "asked 0, from storage 10" in text
    assert "speed: no documents sent to the model" in text


def test_report_shows_the_title_drops(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    text = format_build(build_pairs(cfg, FakeClient(titled=False)), str(cfg.out_dir))
    assert "question without the adventure's title 6" in text

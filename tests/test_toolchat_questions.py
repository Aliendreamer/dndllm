"""Question batches (spec tool-chat: Question batches; design D2, B4–B6)."""

import json
from pathlib import Path

import pytest

from dndllm.config_util import ConfigError
from dndllm.toolchat.config import load_config
from dndllm.toolchat.questions import QuestionsError, write_questions
from dndllm.training.pairs import held_out_documents
from tests.toolchat_fixtures import world, write_report, write_world


def _write(root, **changes):
    cfg = load_config(write_world(root, **changes))
    write_questions(cfg, say=lambda line: None)
    files = sorted(cfg.questions_dir.glob("batch-*.json"))
    return cfg, files, [case for f in files for case in json.loads(f.read_text())]


def test_batches_have_the_configured_size_and_valid_cases(tmp_path):
    _, files, cases = _write(tmp_path)
    assert [f.name for f in files] == [f"batch-{i:03}.json" for i in (1, 2, 3, 4)]
    assert [len(json.loads(f.read_text())) for f in files] == [10] * 4
    assert len({c["id"] for c in cases}) == 40
    for case in cases:  # what the app's loader checks (ManualCases.cs)
        assert case["id"].strip() and case["prompt"].strip() and case["category"]
        assert case["expectedTools"] == ["search_dnd", "get_entity"]
        assert case["answerFacts"]
        assert all(f["variants"] and all(v.strip() for v in f["variants"])
                   for f in case["answerFacts"])


def test_the_same_seed_writes_the_same_files_and_another_seed_others(tmp_path):
    _, a, _ = _write(tmp_path / "a")
    _, b, _ = _write(tmp_path / "b")
    _, c, _ = _write(tmp_path / "c", seed=6)
    assert [f.read_bytes() for f in a] == [f.read_bytes() for f in b]
    assert [f.read_bytes() for f in a] != [f.read_bytes() for f in c]


def test_prompts_are_unique(tmp_path):
    _, pairs = world()
    same = [p | {"id": p["id"] + "x"} for p in pairs]  # every fact twice: the same prompts
    _, _, cases = _write(tmp_path, pairs=pairs + same)
    assert len({c["prompt"] for c in cases}) == len(cases) == 40


def test_held_out_questions_are_from_the_documents_stage_3_holds_out(tmp_path):
    _, _, cases = _write(tmp_path)
    held = held_out_documents(7, {p["doc_id"] for p in world()[1]}, 0.1)
    assert sum(c["set"] == "val" for c in cases) == 4  # 10% of 40
    for case in cases:
        assert (case["set"] == "val") == (case["docId"] in held)


def test_training_never_asks_about_a_held_out_name_from_another_book(tmp_path):
    docs, pairs = world()
    held = held_out_documents(7, {p["doc_id"] for p in pairs}, 0.1)
    write_world(tmp_path)  # every monster gets one of two names: one is held out
    import pyarrow as pa
    import pyarrow.parquet as pq

    held_name = next(d for d in docs if d["id"] in held and d["app"])["id"]
    for name, app in (("app", True), ("other", False)):
        rows = [
            {"id": d["id"], "name": "Twin" if d["id"] == held_name or i % 2 else d["name"]}
            for i, d in enumerate(docs)
            if d["app"] == app
        ]
        pq.write_table(pa.Table.from_pylist(rows), tmp_path / name / "documents.parquet")
    cfg = load_config(tmp_path / "questions.yaml")
    write_questions(cfg, say=lambda line: None)
    cases = [c for f in cfg.questions_dir.glob("*.json") for c in json.loads(f.read_text())]
    assert [c for c in cases if c["set"] == "train" and "Twin" in c["prompt"]] == []


def test_only_the_apps_books_are_asked_about_and_named_as_evidence(tmp_path):
    _, _, cases = _write(tmp_path)
    real = [c for c in cases if c["docId"]]
    assert real and all(not c["docId"].startswith("ADV") for c in real)
    assert all(c["evidence"] == [c["docId"]] for c in real)


def test_2024_questions_always_name_the_edition_and_2014_ones_sometimes(tmp_path):
    _, _, cases = _write(tmp_path)
    new = [c for c in cases if c["docId"].startswith("mm24")]
    old = [c for c in cases if c["docId"].startswith("mm14")]
    other = [c for c in cases if c["docId"].startswith("mpmm")]
    assert new and all("2024" in c["prompt"] for c in new)
    assert 0 < sum("2014" in c["prompt"] for c in old) < len(old)
    assert other and not any("2014" in c["prompt"] or "2024" in c["prompt"] for c in other)


def test_facts_must_be_in_the_tool_results_too_and_hit_dice_are_not_asked(tmp_path):
    _, _, cases = _write(tmp_path)
    for case in (c for c in cases if c["docId"]):
        number = int(case["docId"].rsplit(".m", 1)[1]) + 10
        assert case["answerFacts"] == case["toolDataFacts"] == [{"variants": [str(number)]}]


def test_every_kind_is_asked_in_several_wordings(tmp_path):
    _, _, cases = _write(tmp_path)
    assert {c["category"] for c in cases} == {"ac", "hp", "cr", "not-found"}
    for wording in ("hard is", "AC of"):
        assert any(wording in c["prompt"] for c in cases)


def test_made_up_names(tmp_path):
    _, _, cases = _write(tmp_path)
    made_up = [c for c in cases if c["category"] == "not-found"]
    assert len(made_up) == 2 and {c["set"] for c in made_up} == {"train"}  # 5% of 40
    assert all(c["answerFacts"] == [{"variants": ["not found", "couldn't find"]}] for c in made_up)
    assert all(c["toolDataFacts"] is None for c in made_up)


def test_a_made_up_name_that_exists_is_refused(tmp_path):
    with pytest.raises(QuestionsError, match="monster 3"):
        _write(tmp_path, made_up={"ac": ["monster 3", "Murk Thing"]})


def test_quiz_pairs_are_refused(tmp_path):
    _, pairs = world()
    pairs[0]["set"] = "quiz"
    with pytest.raises(QuestionsError, match="quiz"):
        _write(tmp_path, pairs=pairs)


def test_too_few_facts_are_refused(tmp_path):
    with pytest.raises(QuestionsError, match="only"):
        _write(tmp_path, batches=40)


def test_a_recorded_batch_is_never_changed(tmp_path):
    cfg, files, _ = _write(tmp_path)
    write_report(cfg.reports_dir, 2, [])
    write_questions(cfg, say=lambda line: None)  # the same questions: fine
    before = files[1].read_bytes()
    with pytest.raises(QuestionsError, match="batch-002"):
        _write(tmp_path, seed=6)
    assert files[1].read_bytes() == before


@pytest.mark.parametrize(
    "change,name",
    [
        ({"wordings": {"ac": ["AC?"]}}, "wordings"),
        ({"edition_wordings": ["{question}"]}, "edition_wordings"),
        ({"made_up": {"speed": ["X"]}}, "made_up"),
        ({"not_found": []}, "not_found"),
        ({"expected_tools": []}, "expected_tools"),
        ({"held_out_share": 2}, "held_out_share"),
        ({"surprise": 1}, "surprise"),
    ],
)
def test_bad_settings_are_named(tmp_path, change, name):
    with pytest.raises(ConfigError, match=name):
        load_config(write_world(tmp_path, **change))


def test_the_real_config_loads():
    cfg = load_config(Path(__file__).parents[1] / "configs/toolchat/questions.yaml")
    assert cfg.batches * cfg.batch_size == 500 and cfg.context == 8192
    asked = sum(len(names) for names in cfg.made_up.values())
    assert asked >= round(500 * cfg.made_up_share)

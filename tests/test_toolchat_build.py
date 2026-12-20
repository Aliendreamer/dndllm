"""Training conversations from recordings and reports (spec tool-chat: Training conversations)."""

import json

import pyarrow.parquet as pq
import pytest

from dndllm.toolchat.build import BuildError, build
from dndllm.toolchat.config import load_config
from tests.toolchat_fixtures import (
    TOOLS,
    history,
    recording,
    write_recordings,
    write_report,
    write_world,
)


def case(i, set_="train"):
    return {
        "id": f"c{i}",
        "category": "ac",
        "prompt": f"AC of Monster {i}?",
        "answerFacts": [{"variants": ["13"]}],
        "set": set_,
        "docId": f"mm14.monster.m{i}",
    }


@pytest.fixture
def cfg(tmp_path):
    cfg = load_config(write_world(tmp_path))
    cfg.questions_dir.mkdir(parents=True)
    cases = [case(1), case(2, "val"), case(3), case(4)]
    (cfg.questions_dir / "batch-001.json").write_text(json.dumps(cases))
    return cfg


def run(cfg, recordings, results):
    write_recordings(cfg.raw_dir, recordings)
    write_report(cfg.reports_dir, 1, results)
    lines = []
    counts = build(cfg, say=lines.append)
    return counts, pq.read_table(cfg.conversations).to_pylist(), "\n".join(lines)


def test_a_passed_case_becomes_the_conversation_the_model_saw(cfg):
    counts, rows, _ = run(
        cfg,
        [recording("AC of Monster 1?", "Its AC is 13."), recording("AC of Monster 2?", "13!")],
        [("c1", True, "Its AC is 13."), ("c2", True, "13!")],
    )
    assert counts["passed"] == counts["matched"] == 2
    assert [(r["id"], r["set"], r["doc_id"]) for r in rows] == [
        ("c1", "train", "mm14.monster.m1"),
        ("c2", "val", "mm14.monster.m2"),
    ]
    assert json.loads(rows[0]["tools"]) == TOOLS
    assert json.loads(rows[0]["messages"]) == [
        *history("AC of Monster 1?"),
        {"role": "assistant", "content": "Its AC is 13."},
    ]
    assert rows[0]["facts"] == [["13"]] and rows[0]["tokens"] > 50


def test_failed_cases_and_strangers_are_left_out_and_counted(cfg):
    counts, rows, text = run(
        cfg,
        [
            recording("AC of Monster 1?", "Its AC is 12."),
            recording("AC of Monster 2?", "13!"),
            recording("What is my spell save DC?", "15"),  # someone chatting meanwhile
        ],
        [("c1", False, "Its AC is 12."), ("c2", True, "13!"), ("c3", True, "13 (no recording)")],
    )
    assert [r["id"] for r in rows] == ["c2"]
    assert (counts["cases"], counts["passed"], counts["matched"]) == (3, 2, 1)
    assert counts["unmatched"] == 1 and counts["strangers"] == 1
    assert "wrong-answer" in text


def test_only_the_call_whose_answer_was_scored_is_used(cfg):
    """The app may ask again, and its notes writer sees the prompt too; a call that ends in a tool
    call is not an answer."""
    prompt = "AC of Monster 1?"
    tool_call = {"function": {"name": "get_entity", "arguments": {}}}
    _, rows, _ = run(
        cfg,
        [
            recording(prompt, "", history(prompt)[:2], [tool_call]),
            recording(prompt, "I think 13.", history(prompt)[:2]),
            recording(prompt, "Its AC is 13."),
            recording(prompt, "Notes: they asked about an AC."),
        ],
        [("c1", True, "Its AC is 13.")],
    )
    assert json.loads(rows[0]["messages"])[-1]["content"] == "Its AC is 13."


def test_a_scored_answer_is_matched_on_the_600_characters_the_report_keeps(cfg):
    answer = "AC 13. " * 200
    _, rows, _ = run(
        cfg, [recording("AC of Monster 1?", answer)], [("c1", True, answer)]
    )
    assert json.loads(rows[0]["messages"])[-1]["content"] == answer


@pytest.mark.parametrize("cut", ["�", ""])
def test_the_report_counts_emoji_as_two_characters(cfg, cut):
    """The app cuts at 600 UTF-16 units, perhaps inside an emoji."""
    answer = "AC 13 " + "🐉" * 400
    kept = "AC 13 " + "🐉" * 297
    _, rows, _ = run(
        cfg, [recording("AC of Monster 1?", answer)], [("c1", True, kept + cut)]
    )
    assert len(rows) == 1


def test_text_said_before_a_tool_call_is_part_of_the_scored_answer(cfg):
    messages = history("AC of Monster 1?")
    messages[2]["content"] = "Let me look that up."
    counts, _, _ = run(
        cfg,
        [recording("AC of Monster 1?", "13.", messages)],
        [("c1", True, "Let me look that up.\n13.")],
    )
    assert counts["matched"] == 1


def test_too_long_is_left_out_and_counted(tmp_path, cfg):
    cfg = load_config(write_world(tmp_path, context=2000))
    counts, rows, text = run(
        cfg,
        [
            recording("AC of Monster 1?", "13"),
            recording("AC of Monster 2?", "13", history("AC of Monster 2?", "zx" * 3000)),
        ],
        [("c1", True, "13"), ("c2", True, "13")],
    )
    assert counts["too_long"] == 1 and [r["id"] for r in rows] == ["c1"]
    assert "1 over 2,000 tokens" in text and "stop and decide" in text


def test_the_report_says_whether_enough_conversations_fit(tmp_path, cfg):
    _, _, text = run(cfg, [recording("AC of Monster 1?", "13")], [("c1", True, "13")])
    assert "100% fit" in text and "go on" in text
    short = load_config(write_world(tmp_path, context=20))
    with pytest.raises(BuildError, match="no conversation"):
        run(short, [recording("AC of Monster 1?", "13")], [("c1", True, "13")])


def test_a_conversation_without_a_tool_call_is_unusable(cfg):
    prompt = "AC of Monster 1?"
    counts, rows, _ = run(
        cfg,
        [recording(prompt, "13", history(prompt)[:2]), recording("AC of Monster 2?", "13")],
        [("c1", True, "13"), ("c2", True, "13")],
    )
    assert counts["unusable"] == 1 and [r["id"] for r in rows] == ["c2"]


def _two(cfg, set_, answer, tool="get_entity", **more):
    """Case 1 with this answer and first tool, next to a good case 3."""
    path = cfg.questions_dir / "batch-001.json"
    path.write_text(json.dumps([case(1, set_) | more, case(3)]))
    messages = history("AC of Monster 1?")
    messages[2]["tool_calls"][0]["function"]["name"] = tool
    return run(
        cfg,
        [recording("AC of Monster 1?", answer, messages), recording("AC of Monster 3?", "13")],
        [("c1", True, answer), ("c3", True, "13")],
    )


@pytest.mark.parametrize("set_,kept", [("train", ["c3"]), ("val", ["c1", "c3"])])
def test_a_muddled_answer_is_not_trained_on(cfg, set_, kept):
    counts, rows, text = _two(cfg, set_, "It hits at +10. Its AC is 13.")
    assert [r["id"] for r in rows] == kept
    assert counts["muddled"] == 2 - len(kept)
    assert f"{counts['muddled']} with a muddled answer" in text


@pytest.mark.parametrize("set_,kept", [("train", ["c3"]), ("val", ["c1", "c3"])])
def test_a_wrong_start_is_not_trained_on(cfg, set_, kept):
    counts, rows, text = _two(
        cfg, set_, "13", "search_entities", category="rules", group="rules"
    )
    assert [r["id"] for r in rows] == kept
    assert counts["wrong_start"] == 2 - len(kept)
    assert f"{counts['wrong_start']} begun with a tool that does not fit" in text


def test_a_conversation_says_what_was_asked(cfg):
    _, rows, _ = run(cfg, [recording("AC of Monster 1?", "13")], [("c1", True, "13")])
    assert [(r["kind"], r["asked"], r["name"]) for r in rows] == [("facts", "ac", "Monster 1")]


def test_nothing_recorded_is_refused(cfg):
    with pytest.raises(BuildError, match="report"):
        build(cfg, say=lambda line: None)


def test_a_report_of_another_batch_version_is_refused(cfg):
    with pytest.raises(BuildError, match="c9"):
        run(cfg, [recording("x", "y")], [("c9", True, "y")])


def test_the_report_says_how_each_kind_of_question_did(cfg):
    path = cfg.questions_dir / "batch-001.json"
    run(cfg, [recording("AC of Monster 1?", "AC 13.")], [("c1", True, "AC 13.")])
    cases = json.loads(path.read_text())
    cases[0]["group"] = "crafting"
    path.write_text(json.dumps(cases))
    lines = []
    build(cfg, say=lines.append)
    assert any("crafting 1 of 1" in line for line in lines)

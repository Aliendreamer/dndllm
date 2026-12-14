"""The quiz scorecard (openspec change phase6-quiz-and-chat, spec model-quiz)."""

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from dndllm.config_util import ConfigError
from dndllm.qa.build import PAIR_SCHEMA, QUIZ_FILE, QUIZ_PARTIAL_FILE
from dndllm.quiz.config import load_config
from dndllm.quiz.questions import QuizError, case_edition, case_questions, quiz_questions


def quiz_row(i: int, system="D&D 5e", edition="2024", field="ac", expected=None) -> dict:
    empty = {name: "" for name in PAIR_SCHEMA.names}
    return empty | {
        "id": f"doc{i}.t.{field}",
        "question": f"What is the Armor Class of Goat {i}?",
        "answer": f"Goat {i} has an Armor Class of {10 + i}.",
        "origin": "template",
        "style": "stat",
        "field": field,
        "set": "quiz",
        "doc_id": f"doc{i}",
        "system": system,
        "edition": edition,
        "expected": [[str(10 + i)]] if expected is None else expected,
    }


def write_quiz(qa_dir: Path, rows: list[dict], name=QUIZ_PARTIAL_FILE) -> Path:
    qa_dir.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, schema=PAIR_SCHEMA), qa_dir / name)
    return qa_dir / name


def case(cid, prompt, facts, evidence, category="rules"):
    return {
        "id": cid,
        "category": category,
        "prompt": prompt,
        "answerFacts": [{"variants": v} for v in facts],
        "evidence": evidence,
    }


DEFAULT_CASES = {
    "reference": [
        case(
            "ref.a",
            "What DC is the concentration save after 34 damage?",
            [["dc 17", "17"]],
            ["phb14.rule.concentration"],
        ),
        case(
            "ref.b",
            "In the 2024 rules, what does Flurry of Blows cost?",
            [["focus point"]],
            ["phb24.class.monk"],
            "class",
        ),
        case(
            "ref.nf",
            "What is the CR of the Thornmantle King?",
            [["no such", "not found"]],
            [],
            "not-found",
        ),
    ],
    "crosscheck": [
        case("cross.a", "How far can I move after standing up?", [["half"]], ["phb14.rule.prone"]),
    ],
}


def write_quiz_setup(root: Path, rows=None, cases=None, **changes) -> Path:
    qa_dir, cases_dir = root / "qa", root / "cases"
    write_quiz(qa_dir, rows if rows is not None else [quiz_row(i) for i in range(6)])
    cases_dir.mkdir(parents=True, exist_ok=True)
    for name, items in (cases if cases is not None else DEFAULT_CASES).items():
        (cases_dir / f"{name}.json").write_text(json.dumps(items))
    raw = {
        "qa_dir": str(qa_dir),
        "cases_dir": str(cases_dir),
        "case_sets": ["reference", "crosscheck"],
        "books_2024": ["phb24"],
        "answer_tokens": 6,
        "case_answer_tokens": 8,
        "seed": 3,
        "spot_checks": [{"system": "Cosmere", "edition": "", "question": "Who forged Emberwake?"}],
    } | changes
    path = root / "quiz.yaml"
    path.write_text(json.dumps(raw))
    return path


# --- config -------------------------------------------------------------------------------------


def test_the_shipped_config_loads():
    cfg = load_config("configs/quiz.yaml")
    assert cfg.case_sets == ("reference", "crosscheck")
    assert cfg.answer_tokens == 40 and cfg.case_answer_tokens == 160
    assert cfg.mlflow_experiment == "dndllm-quiz" and cfg.spot_checks


@pytest.mark.parametrize(
    "change, message",
    [
        ({"answer_tokens": 0}, "answer_tokens"),
        ({"case_sets": []}, "case_sets"),
        ({"oops": 1}, "unknown"),
        ({"spot_checks": [{"system": "x"}]}, "spot_checks"),
        ({"mlflow_experiment": "q"}, "mlflow_tracking_uri"),
    ],
)
def test_bad_configs_are_refused(tmp_path, change, message):
    with pytest.raises(ConfigError, match=message):
        load_config(write_quiz_setup(tmp_path, **change))


# --- questions ----------------------------------------------------------------------------------


def test_quiz_pairs_with_expected_facts_are_asked(tmp_path):
    rows = [quiz_row(i) for i in range(4)] + [quiz_row(9, expected=[])]
    cfg = load_config(write_quiz_setup(tmp_path, rows=rows))
    asked = quiz_questions(cfg)
    assert [q.id for q in asked.questions] == [f"doc{i}.t.ac" for i in range(4)]
    assert asked.file.name == QUIZ_PARTIAL_FILE and not asked.sample
    first = asked.questions[0]
    assert first.expected == [["10"]] and first.group == "dnd-2024" and first.sub == "ac"
    assert first.system_line == "D&D 5e 2024" and first.tokens == 6


def test_the_full_builds_quiz_file_wins(tmp_path):
    cfg = load_config(write_quiz_setup(tmp_path))
    write_quiz(cfg.qa_dir, [quiz_row(1)], QUIZ_FILE)
    assert quiz_questions(cfg).file.name == QUIZ_FILE


def test_no_quiz_file_is_refused_with_the_command_that_writes_it(tmp_path):
    cfg = load_config(write_quiz_setup(tmp_path))
    (cfg.qa_dir / QUIZ_PARTIAL_FILE).unlink()
    with pytest.raises(QuizError, match="dndllm qa partial"):
        quiz_questions(cfg)


def test_a_sample_is_seeded_proportional_and_keeps_every_edition(tmp_path):
    rows = [quiz_row(i, edition="2024") for i in range(30)] + [
        quiz_row(100 + i, edition="2014") for i in range(3)
    ]
    cfg = load_config(write_quiz_setup(tmp_path, rows=rows))
    sample = quiz_questions(cfg, limit=10)
    groups = [q.group for q in sample.questions]
    assert sample.sample and len(groups) == 10
    assert groups.count("dnd-2014") == 1 and groups.count("dnd-2024") == 9
    assert [q.id for q in quiz_questions(cfg, limit=10).questions] == [
        q.id for q in sample.questions
    ]


@pytest.mark.parametrize(
    "prompt, evidence, edition",
    [
        ("In the 2024 rules, x?", ["phb14.a"], "2024"),
        ("Using 2014 rules?", ["phb24.a"], "2014"),
        ("x?", ["phb24.a"], "2024"),
        ("x?", ["phb14.a", "xge.b"], "2014"),
        ("x?", ["phb24.a", "phb14.b"], "both"),
        ("x?", [], "both"),
    ],
)
def test_case_edition(prompt, evidence, edition):
    assert case_edition(prompt, evidence, ("phb24",)) == edition


def test_cases_keep_their_prompt_and_facts(tmp_path):
    cfg = load_config(write_quiz_setup(tmp_path))
    asked = case_questions(cfg)
    assert [q.id for q in asked.questions] == ["ref.a", "ref.b", "ref.nf", "cross.a"]
    first = asked.questions[0]
    assert first.question == DEFAULT_CASES["reference"][0]["prompt"]
    assert first.expected == [["dc 17", "17"]] and first.group == "reference"
    assert first.sub == "rules" and first.system_line == "D&D 5e 2014" and first.tokens == 8
    assert set(asked.hashes) == {"reference.json", "crosscheck.json"}


def test_an_unreadable_case_file_is_refused_by_name(tmp_path):
    cfg = load_config(write_quiz_setup(tmp_path))
    (cfg.cases_dir / "crosscheck.json").write_text("{not json")
    with pytest.raises(QuizError, match="crosscheck.json"):
        case_questions(cfg)


def test_a_quiz_file_without_expected_facts_is_refused(tmp_path):
    cfg = load_config(write_quiz_setup(tmp_path, rows=[quiz_row(1, expected=[])]))
    with pytest.raises(QuizError, match="expected facts.*dndllm qa partial"):
        quiz_questions(cfg)


def test_a_case_without_facts_is_refused_by_id(tmp_path):
    cases = {"reference": [case("ref.empty", "x?", [], ["phb14.a"])], "crosscheck": []}
    cfg = load_config(write_quiz_setup(tmp_path, cases=cases))
    with pytest.raises(QuizError, match="ref.empty"):
        case_questions(cfg)


def test_a_sample_never_exceeds_the_limit(tmp_path):
    systems = [("D&D 5e", e) for e in ("2014", "2024", "both")] + [("Cosmere", "")]
    rows = [
        quiz_row(10 * k + i, system=s, edition=e)
        for k, (s, e) in enumerate(systems)
        for i in range(5)
    ]
    cfg = load_config(write_quiz_setup(tmp_path, rows=rows))
    assert len(quiz_questions(cfg, limit=3).questions) == 3

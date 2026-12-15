"""Scoring a checkpoint (spec model-quiz: Quiz scorecard, Scorecard in MLflow)."""

import json

import pytest
import yaml

from dndllm.quiz import run as quiz_run
from dndllm.quiz.config import load_config as load_quiz_config
from dndllm.quiz.questions import QuizError
from dndllm.training import tracking
from dndllm.training.config import load_config as load_train_config
from dndllm.training.loop import train
from tests.test_quiz import quiz_row, write_quiz_setup
from tests.test_training_tracking import FakeMlflow
from tests.training_fixtures import MODEL, make_pairs_run


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    """A tiny pairs run trained for 12 steps: (train config, its checkpoints)."""
    root = tmp_path_factory.mktemp("run")
    path = make_pairs_run(root, milestone_steps=6)
    train(load_train_config(path), device="cpu", say=lambda line: None)
    checkpoints = sorted((root / "run" / "checkpoints").glob("step-*.pt"))
    return path, checkpoints


def _rows():
    rows = [quiz_row(i) for i in range(4)]
    return [r | {"question": f"the gold {i}?", "expected": [["the"]]} for i, r in enumerate(rows)]


def _quiz(tmp_path, trained, checkpoint=None, **options):
    path, checkpoints = trained
    lines: list[str] = []
    cfg = load_quiz_config(write_quiz_setup(tmp_path, rows=_rows(), **options.pop("config", {})))
    report = quiz_run.run_quiz(
        checkpoint or checkpoints[-1], path, cfg, device="cpu", say=lines.append, **options
    )
    return report, lines


def test_the_report_holds_every_question_and_the_scores(tmp_path, trained):
    report, lines = _quiz(tmp_path, trained)
    kinds = [q["kind"] for q in report["questions"]]
    assert kinds.count("quiz") == 4 and kinds.count("case") == 4 and kinds.count("spot") == 1
    first = report["questions"][0]
    assert set(first) >= {"id", "question", "system_line", "expected", "answer", "passed"}
    assert "passed" not in report["questions"][-1]  # a spot-check is shown, not scored
    scores = report["scores"]
    assert set(scores) >= {
        "quiz/overall",
        "quiz/dnd-2024",
        "quiz/field/ac",
        "cases/reference",
        "cases/crosscheck",
        "cases/reference/rules",
    }
    assert 0 <= scores["quiz/overall"] <= 1
    saved = trained[1][-1].parent.parent / "quiz" / f"{trained[1][-1].stem}.json"
    assert json.loads(saved.read_text())["scores"] == scores
    assert report["checkpoint_sha256"] and report["quiz_file"].endswith("quiz-partial.parquet")
    text = "\n".join(lines)
    assert "quiz pairs" in text and "reference" in text and "Who forged Emberwake?" in text


def test_the_same_checkpoint_gives_the_same_answers(tmp_path, trained):
    first, _ = _quiz(tmp_path / "a", trained)
    again, _ = _quiz(tmp_path / "b", trained)
    assert first["questions"] == again["questions"] and first["scores"] == again["scores"]


def test_a_sample_is_said_and_saved_apart(tmp_path, trained):
    report, lines = _quiz(tmp_path, trained, limit=2)
    assert report["sample"] == 2 and sum(q["kind"] == "quiz" for q in report["questions"]) == 2
    assert any("sample" in line for line in lines)
    folder = trained[1][-1].parent.parent / "quiz"
    assert (folder / f"{trained[1][-1].stem}-sample-2.json").exists()


def test_not_a_checkpoint_is_refused(tmp_path, trained):
    bad = tmp_path / "bad.pt"
    bad.write_bytes(b"nope")
    with pytest.raises(QuizError, match="bad.pt"):
        _quiz(tmp_path, trained, checkpoint=bad)


def test_another_model_layout_is_refused(tmp_path, trained):
    path, checkpoints = trained
    other = tmp_path / "other"
    other.mkdir()
    raw = yaml.safe_load(path.read_text())
    (other / "model.yaml").write_text(yaml.safe_dump({**MODEL, "context": 64, "layers": 3}))
    raw["model"] = str(other / "model.yaml")
    (other / "train.yaml").write_text(yaml.safe_dump(raw))
    cfg = load_quiz_config(write_quiz_setup(tmp_path, rows=_rows()))
    with pytest.raises(QuizError, match="other settings: layers"):
        quiz_run.run_quiz(checkpoints[-1], other / "train.yaml", cfg, device="cpu", say=print)


def test_each_checkpoint_is_one_mlflow_run_with_the_same_metrics(tmp_path, trained, monkeypatch):
    server = FakeMlflow()
    monkeypatch.setattr(tracking, "connect", lambda uri: server)
    mlflow = {"mlflow_tracking_uri": "http://mlflow.test", "mlflow_experiment": "dndllm-quiz"}
    for checkpoint in trained[1][-2:]:
        _quiz(tmp_path / checkpoint.stem, trained, checkpoint=checkpoint, config=mlflow)
    first, second = server.runs.values()
    assert server.experiments == ["dndllm-quiz"]
    assert first.name.endswith(trained[1][-2].stem) and second.name.endswith(trained[1][-1].stem)
    names = lambda r: {key for key, _, _ in r.points}  # noqa: E731
    assert names(first) == names(second) and "quiz/overall" in names(first)
    assert first.params["checkpoint_sha256"] and "report.json" in first.files
    assert first.statuses[-1] == "FINISHED"


def test_mlflow_down_warns_once_and_still_writes_the_report(tmp_path, trained, monkeypatch):
    server = FakeMlflow()
    server.down = True
    monkeypatch.setattr(tracking, "connect", lambda uri: server)
    mlflow = {"mlflow_tracking_uri": "http://mlflow.test", "mlflow_experiment": "dndllm-quiz"}
    report, lines = _quiz(tmp_path, trained, config=mlflow)
    assert sum("MLflow" in line for line in lines) == 1
    assert report["scores"]


def test_cli_quiz_scores_and_refuses_clearly(tmp_path, trained, capsys):
    from dndllm.cli import main

    path, checkpoints = trained
    quiz_cfg = write_quiz_setup(tmp_path, rows=_rows())
    args = ["quiz", str(checkpoints[-1]), "--config", str(path), "--quiz-config", str(quiz_cfg)]
    assert main([*args, "--device", "cpu"]) == 0
    assert "quiz pairs" in capsys.readouterr().out
    missing = [
        "quiz",
        str(tmp_path / "nope.pt"),
        "--config",
        str(path),
        "--quiz-config",
        str(quiz_cfg),
    ]
    assert main([*missing, "--device", "cpu"]) == 1
    assert "nope.pt" in capsys.readouterr().out

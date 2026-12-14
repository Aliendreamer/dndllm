"""The run log's copy in MLflow, against a fake server (spec: Run shown in MLflow)."""

import time
from collections import Counter
from types import SimpleNamespace

import pytest
import yaml

from dndllm.training import loop, tracking
from dndllm.training.checkpoints import latest
from dndllm.training.config import TrainingError, load_config
from dndllm.training.tracking import Tracker
from tests.test_training_run import rows, run, weights
from tests.training_fixtures import make_run

STEPS = list(range(1, 13))


class FakeMlflow:
    """Remembers what it was sent, unless it is down."""

    def __init__(self):
        self.down, self.runs, self.experiments, self.requests = False, {}, [], 0

    def _answer(self):
        self.requests += 1
        if self.down:
            raise ConnectionError("no answer")

    def get_experiment_by_name(self, name):
        self._answer()
        return SimpleNamespace(experiment_id="5") if name in self.experiments else None

    def create_experiment(self, name):
        self._answer()
        self.experiments.append(name)
        return "5"

    def create_run(self, experiment_id, run_name):
        self._answer()
        run_id = f"run{len(self.runs)}"
        self.runs[run_id] = SimpleNamespace(
            name=run_name, params={}, points=[], files={}, statuses=["RUNNING"], sizes=[]
        )
        return SimpleNamespace(info=SimpleNamespace(run_id=run_id))

    def log_batch(self, run_id, metrics=(), params=()):
        self._answer()
        target = self.runs[run_id]
        target.params.update({p.key: p.value for p in params})
        target.points += [(m.key, m.step, m.value) for m in metrics]
        target.sizes.append(len(metrics))

    def log_text(self, run_id, text, artifact_file):
        self._answer()
        self.runs[run_id].files[artifact_file] = text

    def update_run(self, run_id, status):
        self._answer()
        self.runs[run_id].statuses.append(status)

    def set_terminated(self, run_id, status):
        self._answer()
        self.runs[run_id].statuses.append(status)

    def steps(self, name, run_id="run0"):
        return [step for key, step, _ in self.runs[run_id].points if key == name]


@pytest.fixture
def server(monkeypatch):
    fake = FakeMlflow()
    monkeypatch.setattr(tracking, "connect", lambda uri: fake)
    return fake


@pytest.fixture
def path(tmp_path):
    return make_run(
        tmp_path,
        mlflow_tracking_uri="http://mlflow.test",
        mlflow_experiment="pretraining",
        sample_prompts=["the goblin", "gold in"],
        sample_tokens=5,
    )


def test_a_run_is_sent_whole(path, server):
    run(path)
    (sent,) = server.runs.values()
    assert server.experiments == ["pretraining"] and sent.name == "run"
    assert sent.params["lr"] == "0.01" and sent.params["model.layers"] == "1"
    assert sent.params["general.gutenberg"] == "0.1"
    assert server.steps("train/loss") == STEPS
    assert server.steps("held_out/english") == server.steps("held_out/dnd") == [0, 5, 10, 12]
    assert [v for k, _, v in sent.points if k == "train/loss"] == [
        r["loss"] for r in rows(path, "train")
    ]
    assert {k for k, _, _ in sent.points if not k.startswith("held_out/")} == {
        *tracking.NAMES.values(),
        "readable/loss_avg100",  # a 12-step run has no copies from step 500
    }
    assert list(sent.files) == [f"samples/step-{n:09}.txt" for n in (0, 5, 10, 12)]
    assert "[the goblin]" in sent.files["samples/step-000000012.txt"]
    assert sent.statuses == ["RUNNING", "FINISHED"]


def test_numbers_are_sent_while_training(path, server, monkeypatch):
    monkeypatch.setattr(tracking, "EVERY", 0.01)
    real, seen = loop.learning_rate, []

    def wait_for_mlflow(step, cfg):
        if step == 3:
            end = time.monotonic() + 10
            while not (server.runs and 3 in server.steps("train/loss")):
                assert time.monotonic() < end
                time.sleep(0.01)
            seen.append(step)
        return real(step, cfg)

    monkeypatch.setattr(loop, "learning_rate", wait_for_mlflow)
    run(path)
    assert seen == [3] and server.steps("train/loss") == STEPS


def test_a_continued_run_goes_on_in_the_same_place(path, server):
    run(path, stop_at=4)
    run(path)
    assert server.steps("train/loss") == STEPS
    assert server.runs["run0"].statuses == ["RUNNING", "KILLED", "RUNNING", "FINISHED"]


def test_steps_repeated_after_a_crash_are_sent_once(path, server):
    run(path, stop_at=4)
    run_dir = load_config(path).run_dir
    kept = latest(run_dir).read_bytes()
    run(path, stop_at=8)  # ... then pretend its checkpoint was never written
    latest(run_dir).unlink()
    (run_dir / "checkpoints" / "step-000000004.pt").write_bytes(kept)
    run(path)
    assert server.steps("train/loss") == STEPS
    assert set(Counter((k, s) for k, s, _ in server.runs["run0"].points).values()) == {1}


def test_a_run_started_over_gets_a_new_mlflow_run(path, server):
    run(path, stop_at=3)
    latest(load_config(path).run_dir).unlink()
    run(path)
    assert server.steps("train/loss", "run0") == [1, 2, 3]
    assert server.steps("train/loss", "run1") == STEPS


def test_started_over_while_down_never_joins_the_old_run(path, server):
    run(path, stop_at=3)
    latest(load_config(path).run_dir).unlink()
    server.down = True
    run(path, stop_at=2)
    server.down = False
    run(path)
    assert server.steps("train/loss", "run0") == [1, 2, 3]
    assert server.steps("train/loss", "run1") == STEPS


def test_another_experiment_gets_everything(path, server):
    run(path, stop_at=3)
    path.write_text(path.read_text().replace("pretraining", "elsewhere"))
    run(path)
    assert server.steps("train/loss", "run1") == STEPS


def test_down_until_the_end_then_sent_by_the_same_command(path, server, capsys):
    server.down, said = True, []
    cfg = load_config(path)
    loop.train(cfg, device="cpu", say=said.append)
    assert len(rows(path, "train")) == 12
    assert sum("no answer" in line for line in said) == 1
    assert any("same command" in line for line in said)
    server.down = False
    assert run(path)["finished"]
    assert server.steps("train/loss") == STEPS
    assert server.runs["run0"].statuses[-1] == "FINISHED"
    before = server.requests
    run(path)  # nothing is missing now
    assert server.requests == before


def test_down_for_a_while(path, server):
    server.down, said = True, []
    run(path)
    tracker = Tracker(load_config(path), fresh=True, say=said.append)
    assert not tracker.turn("RUNNING") and not tracker.turn("RUNNING")
    server.down = False
    assert tracker.turn("RUNNING") and tracker.turn("RUNNING")
    assert len(said) == 2 and "no answer" in said[0] and "back" in said[1]
    assert server.steps("train/loss") == STEPS


def test_a_line_still_being_written_waits(path, server):
    run(path)
    log = load_config(path).run_dir / "metrics.jsonl"
    whole = log.read_bytes()
    log.write_bytes(whole[:-20])
    tracker = Tracker(load_config(path), fresh=True, say=print)
    assert tracker.turn()
    sent = len(server.runs["run1"].points) + len(server.runs["run1"].files)
    log.write_bytes(whole)
    assert tracker.turn()
    assert len(server.runs["run1"].points) + len(server.runs["run1"].files) == sent + 1


def test_big_logs_go_in_several_requests(path, server, monkeypatch):
    monkeypatch.setattr(tracking, "BATCH", 20)
    run(path)
    assert max(server.runs["run0"].sizes) <= 20
    assert server.steps("train/loss") == STEPS


def test_a_failed_run_is_marked_failed(path, server, monkeypatch):
    real = loop.F.cross_entropy
    monkeypatch.setattr(loop.F, "cross_entropy", lambda *a, **k: real(*a, **k) * float("nan"))
    with pytest.raises(TrainingError):
        run(path)
    assert server.runs["run0"].statuses[-1] == "FAILED"


def test_a_hanging_server_does_not_hold_up_the_end(path, server, monkeypatch):
    monkeypatch.setattr(tracking, "LAST_WAIT", 0.05)
    monkeypatch.setattr(server, "_answer", lambda: time.sleep(5))
    start, said = time.monotonic(), []
    assert loop.train(load_config(path), device="cpu", say=said.append)["finished"]
    assert time.monotonic() - start < 4
    assert any("same command" in line for line in said)


def test_nothing_is_sent_without_a_server(tmp_path, server):
    run(make_run(tmp_path))
    assert server.requests == 0


def test_what_is_shown_may_change_and_does_not_change_the_weights(path, server, tmp_path):
    run(path, stop_at=6)
    raw = yaml.safe_load(path.read_text())
    raw |= {"sample_prompts": ["the dragon"], "sample_tokens": 3}
    path.write_text(yaml.safe_dump(raw, sort_keys=False))
    run(path)
    plain = make_run(tmp_path / "plain")
    run(plain)
    for name, value in weights(path).items():
        assert value.equal(weights(plain)[name]), name


def test_same_weights_write_the_same_text(path, server):
    run(path)
    first = rows(path, "sample")
    for file in (latest(load_config(path).run_dir), load_config(path).run_dir / "metrics.jsonl"):
        file.unlink()
    run(path)
    again = rows(path, "sample")
    assert [r["samples"] for r in first] == [r["samples"] for r in again]
    assert [s["prompt"] for s in first[0]["samples"]] == ["the goblin", "gold in"]
    assert all(isinstance(s["text"], str) for s in first[0]["samples"])


def test_text_longer_than_the_context(path, server):
    text = path.read_text().replace("sample_tokens: 5", "sample_tokens: 40")
    path.write_text(text)
    assert run(path, stop_at=1)["step"] == 1


def test_no_prompts_no_text(tmp_path):
    path = make_run(tmp_path)
    run(path)
    assert rows(path, "sample") == []


def _write_log(cfg, steps, val_every=100):
    """A synthetic run log: a train row per step, a val row every `val_every` steps."""
    import json

    cfg.run_dir.mkdir(parents=True, exist_ok=True)
    lines = []
    for step in steps:
        train = dict(loss=10.0 - step / 100, lr=0.001, grad_norm=0.5, tokens_per_s=9)
        train |= dict(gpu_gb=1.0, hours_left=1.0)
        lines.append({"kind": "train", "step": step, "time": step, **train})
        if step % val_every == 0:
            lines.append({"kind": "val", "step": step, "time": step, "losses": {"dnd": 3.0}})
    with (cfg.run_dir / "metrics.jsonl").open("a") as file:
        file.writelines(json.dumps(row) + "\n" for row in lines)


def _points(server, name):
    return {step: value for key, step, value in server.runs["run0"].points if key == name}


def test_readable_curves(path, server):
    cfg = load_config(path)
    _write_log(cfg, range(1, 601))
    assert Tracker(cfg, fresh=True, say=lambda line: None).turn()
    smooth = _points(server, "readable/loss_avg100")
    assert sorted(smooth) == list(range(1, 601))
    assert smooth[1] == pytest.approx(9.99)  # only one step so far
    assert smooth[3] == pytest.approx((9.99 + 9.98 + 9.97) / 3)
    assert smooth[600] == pytest.approx(sum(10 - s / 100 for s in range(501, 601)) / 100)
    late = "readable/from_step_500/"
    assert sorted(_points(server, late + "loss")) == list(range(500, 601))
    assert _points(server, late + "loss_avg100")[600] == smooth[600]
    assert _points(server, late + "held_out/dnd") == {500: 3.0, 600: 3.0}
    assert 400 in _points(server, "held_out/dnd")  # the raw curves keep every step


def test_smoothed_curve_is_the_same_after_a_restart(path, server, tmp_path):
    cfg = load_config(path)
    _write_log(cfg, range(1, 301))
    Tracker(cfg, fresh=True, say=lambda line: None).turn()
    _write_log(cfg, range(301, 601))
    Tracker(cfg, fresh=False, say=lambda line: None).turn()  # a new session reads the log again
    split = _points(server, "readable/loss_avg100")
    assert sorted(split) == list(range(1, 601))

    whole = make_run(
        tmp_path / "whole", mlflow_tracking_uri="http://mlflow.test", mlflow_experiment="x"
    )
    cfg_whole = load_config(whole)
    _write_log(cfg_whole, range(1, 601))
    server.runs.clear()
    Tracker(cfg_whole, fresh=True, say=lambda line: None).turn()
    assert _points(server, "readable/loss_avg100") == split


def test_a_failed_turn_does_not_count_rows_twice(path, server):
    cfg = load_config(path)
    _write_log(cfg, range(1, 4))
    tracker = Tracker(cfg, fresh=True, say=lambda line: None)
    server.down = True
    assert not tracker.turn()
    server.down = False
    assert tracker.turn()
    assert _points(server, "readable/loss_avg100")[3] == pytest.approx((9.99 + 9.98 + 9.97) / 3)


def test_long_context_checks_are_sent_under_their_own_names():
    row = {"kind": "long", "step": 3, "scores": {"english_q1": 3.1, "passkey": 0.5}}
    assert "long" in tracking.KINDS
    assert tracking._numbers(row) == {"long/english_q1": 3.1, "long/passkey": 0.5}

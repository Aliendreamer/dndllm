"""The training run: resume, saving, trustworthy numbers (spec: pretraining)."""

import fcntl
import json
import os
import shutil
import signal

import pytest
import torch
import torch.nn.functional as F
import yaml

from dndllm.cli import main
from dndllm.training import loop
from dndllm.training.checkpoints import latest, save
from dndllm.training.config import TrainingError, load_config
from dndllm.training.data import open_mix
from dndllm.training.loop import Trend, learning_rate, train
from tests.cli_helpers import assert_clean_fail
from tests.training_fixtures import make_run


def run(path, **options) -> dict:
    return train(load_config(path), device="cpu", say=lambda line: None, **options)


def log(path) -> list[dict]:
    file = load_config(path).run_dir / "metrics.jsonl"
    return [json.loads(line) for line in file.read_text().splitlines()]


def rows(path, kind: str) -> list[dict]:
    return [r for r in log(path) if r["kind"] == kind]


def numbers(path) -> list[tuple]:
    """What must repeat exactly: not speeds and times."""
    kept = ("step", "loss", "lr", "grad_norm", "losses")
    return [tuple(r.get(k) for k in kept) for r in log(path) if r["kind"] != "start"]


def weights(path) -> dict:
    return torch.load(latest(load_config(path).run_dir), weights_only=True)["model"]


def assert_same_result(a, b):
    assert numbers(a) == numbers(b)
    for name, value in weights(a).items():
        assert torch.equal(value, weights(b)[name]), name


@pytest.fixture
def path(tmp_path):
    return make_run(tmp_path / "a")


@pytest.fixture
def other(tmp_path):
    return make_run(tmp_path / "b")


def test_trains_to_the_end_and_learns(path):
    result = run(path)
    train_rows = rows(path, "train")
    assert result["step"] == 12 and result["finished"]
    assert [r["step"] for r in train_rows] == list(range(1, 13))
    assert train_rows[-1]["loss"] < train_rows[0]["loss"] - 0.5
    assert latest(load_config(path).run_dir).name == "step-000000012.pt"


def test_a_finished_run_does_nothing_more(path):
    run(path)
    before = log(path)
    assert run(path)["finished"]
    assert log(path) == before


@pytest.mark.parametrize("stops", [[5], [3, 4, 11], [12]])
def test_stopped_and_continued_equals_uninterrupted(path, other, stops):
    for step in stops:
        assert run(path, stop_at=step)["step"] == step
    run(path)
    run(other)
    assert_same_result(path, other)


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_ctrl_c_finishes_the_step_saves_and_continues(path, other, monkeypatch, sig):
    real, calls = loop.learning_rate, []

    def press(step, cfg):
        calls.append(step)
        if len(calls) == 4:
            os.kill(os.getpid(), sig)
        return real(step, cfg)

    before = signal.getsignal(sig)
    monkeypatch.setattr(loop, "learning_rate", press)
    result = run(path)
    assert result["step"] == 4 and not result["finished"]
    assert latest(load_config(path).run_dir).name == "step-000000004.pt"
    assert signal.getsignal(sig) is before
    run(path)
    run(other)
    assert_same_result(path, other)


def test_steps_lost_in_a_crash_leave_no_lines(path, other):
    run(path, stop_at=4)
    run_dir = load_config(path).run_dir
    kept = latest(run_dir).read_bytes()
    run(path, stop_at=8)  # ... then pretend its checkpoint was never written
    latest(run_dir).unlink()
    (run_dir / "checkpoints" / "step-000000004.pt").write_bytes(kept)
    with (run_dir / "metrics.jsonl").open("a") as f:
        f.write('{"kind": "tra')  # cut off mid-write
    run(path)
    run(other)
    assert_same_result(path, other)


def test_crash_before_the_first_checkpoint_starts_over(path, other):
    run(path, stop_at=3)
    latest(load_config(path).run_dir).unlink()
    run(path)
    run(other)
    assert_same_result(path, other)


def test_saves_at_milestones_on_time_and_keeps_two(path, monkeypatch):
    raw = yaml.safe_load(path.read_text())
    path.write_text(yaml.safe_dump({**raw, "milestone_steps": 4}, sort_keys=False))
    monkeypatch.setattr(loop, "MINUTE", 0)  # every step is due
    run(path)
    names = sorted(p.name for p in (load_config(path).run_dir / "checkpoints").iterdir())
    assert names == [f"step-{n:09}.pt" for n in (4, 8, 11, 12)]


def test_half_written_files_are_cleaned_up(tmp_path):
    folder = tmp_path / "checkpoints"
    folder.mkdir()
    (folder / "step-000000003.pt.tmp").write_bytes(b"x")
    assert latest(tmp_path) is None
    save(tmp_path, 5, {"step": 5}, milestone_steps=100)
    assert [p.name for p in folder.iterdir()] == ["step-000000005.pt"]


@pytest.mark.parametrize("field, value", [("lr", 0.02), ("seed", 8), ("game_share", 0.03)])
def test_changed_config_is_refused(path, field, value):
    run(path, stop_at=3)
    raw = yaml.safe_load(path.read_text())
    path.write_text(yaml.safe_dump({**raw, field: value}, sort_keys=False))
    with pytest.raises(TrainingError, match=field):
        run(path)


def test_changed_model_tokens_or_tokenizer_is_refused(path):
    run(path, stop_at=3)
    root = path.parent
    model, index = root / "model.yaml", root / "tokens/dnd/index.json"
    for file, old, new, word in [
        (model, "ff_width: 24", "ff_width: 32", "model"),
        (index, '"sha1": "train', '"sha1": "other', "dnd"),
    ]:
        text = file.read_text()
        assert old in text
        file.write_text(text.replace(old, new))
        with pytest.raises(TrainingError, match=word):
            run(path)
        file.write_text(text)
    tok = root / "tokenizer/tokenizer.json"
    tok.write_text(tok.read_text() + "\n")
    with pytest.raises(RuntimeError, match="tokenizer"):
        run(path)


def test_intervals_and_moved_folders_may_change(path):
    run(path, stop_at=3)
    raw = yaml.safe_load(path.read_text())
    shutil.move(path.parent / "tokens", path.parent / "moved")
    changes = dict(
        eval_steps=2,
        eval_windows=2,
        checkpoint_minutes=1,
        milestone_steps=50,
        tokens_dir=str(path.parent / "moved"),
    )
    path.write_text(yaml.safe_dump({**raw, **changes}, sort_keys=False))
    assert run(path)["finished"]


def test_unreadable_checkpoint_stops_the_run(path):
    run(path, stop_at=3)
    run(path, stop_at=4)
    newest = latest(load_config(path).run_dir)
    newest.write_bytes(newest.read_bytes()[:500])
    with pytest.raises(TrainingError, match="step-000000004.pt"):
        run(path)


def test_second_start_is_refused(path):
    cfg = load_config(path)
    cfg.run_dir.mkdir(parents=True)
    with (cfg.run_dir / "lock").open("w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        with pytest.raises(TrainingError, match="already running"):
            run(path)


def test_vocabulary_must_match_the_tokenizer(path):
    model = path.parent / "model.yaml"
    model.write_text(model.read_text().replace("vocab_size: 300", "vocab_size: 256"))
    with pytest.raises(TrainingError, match="256.*300"):
        run(path)


def test_logged_loss_checked_by_hand(path):
    """Score step 4's windows with the weights saved after step 3, without the loop's help."""
    run(path, stop_at=3)
    cfg = load_config(path)
    model = loop.Qwen3(cfg.model)
    model.load_state_dict(weights(path))
    ids = torch.tensor(open_mix(cfg).windows(3 * 4, 4).astype(int))
    with torch.no_grad():
        log_chance = F.log_softmax(model(ids[:, :-1]), dim=-1)
    by_hand = -log_chance.gather(-1, ids[:, 1:, None]).mean().item()
    run(path, stop_at=4)
    assert rows(path, "train")[3]["loss"] == pytest.approx(by_hand, rel=1e-5)


def test_splitting_the_batch_changes_nothing(tmp_path):
    whole = make_run(tmp_path / "whole", batch_size=4, accumulate=1)
    split = make_run(tmp_path / "split", batch_size=1, accumulate=4)
    run(whole)
    run(split)
    for a, b in zip(rows(whole, "train"), rows(split, "train"), strict=True):
        assert a["loss"] == pytest.approx(b["loss"], rel=1e-3)
    for name, value in weights(whole).items():
        assert torch.allclose(value, weights(split)[name], atol=1e-3), name


def test_a_full_disk_leaves_no_half_written_file(tmp_path, monkeypatch):
    def fail(state, path):
        path.write_bytes(b"half")
        raise RuntimeError("disk full")

    monkeypatch.setattr(torch, "save", fail)
    with pytest.raises(TrainingError, match="disk full"):
        save(tmp_path, 5, {}, milestone_steps=100)
    assert list((tmp_path / "checkpoints").iterdir()) == []


def test_loss_that_is_not_a_number_stops_without_saving(path, monkeypatch):
    run(path, stop_at=3)
    real = F.cross_entropy
    monkeypatch.setattr(loop.F, "cross_entropy", lambda *a, **k: real(*a, **k) * float("nan"))
    with pytest.raises(TrainingError, match="step 4"):
        run(path)
    assert latest(load_config(path).run_dir).name == "step-000000003.pt"


def test_trend_accepts_noise_and_refuses_a_climb():
    trend = Trend()
    for loss in [10] + [4] * 400 + [12] + [4] * 5:
        assert not trend.add(loss)
    assert any(trend.add(7.0) for _ in range(100))
    again = Trend(*trend.state())
    assert again.state() == trend.state()


def test_learning_rate_rises_then_falls_to_a_tenth(path):
    cfg = load_config(path)
    rates = [learning_rate(step, cfg) for step in range(12)]
    assert rates[0] == pytest.approx(0.005) and rates[1] == pytest.approx(0.01)
    assert rates[1:] == sorted(rates[1:], reverse=True)
    assert rates[-1] == pytest.approx(0.001)


def test_validation_per_source(path):
    run(path)
    val = rows(path, "val")
    assert [r["step"] for r in val] == [0, 5, 10, 12]
    losses = val[-1]["losses"]
    assert set(losses) == {
        "english",
        "fineweb_edu",
        "cosmopedia",
        "gutenberg",
        "dnd",
        "dnd_5etools",
        "cosmere",
    }
    mix = 0.7 * losses["fineweb_edu"] + 0.2 * losses["cosmopedia"] + 0.1 * losses["gutenberg"]
    assert losses["english"] == pytest.approx(mix)


def test_log_lines_hold_every_number(path):
    run(path)
    row = rows(path, "train")[0]
    assert set(row) == {
        "kind",
        "step",
        "tokens",
        "loss",
        "lr",
        "grad_norm",
        "tokens_per_s",
        "gpu_gb",
        "hours_left",
        "time",
    }
    assert row["tokens"] == 64


def test_command_trains_stops_and_continues(path, capsys):
    args = ["train", "--config", str(path), "--device", "cpu"]
    assert main([*args, "--stop-at", "5"]) == 0
    out = capsys.readouterr().out
    assert "stopped at step 5" in out and "same command" in out and "English" in out
    assert main(args) == 0
    out = capsys.readouterr().out
    assert "continuing from step 5" in out and "finished" in out
    assert main(args) == 0
    assert "already finished" in capsys.readouterr().out


@pytest.mark.parametrize(
    "break_it, word",
    [
        (lambda root: (root / "train.yaml").unlink(), "train.yaml"),
        (lambda root: (root / "model.yaml").unlink(), "model"),
        (lambda root: shutil.rmtree(root / "tokens" / "dnd"), "dnd"),
        (lambda root: (root / "tokens/dnd/train-00000.bin").unlink(), "train-00000.bin"),
        (lambda root: (root / "tokens/dnd/train-00000.bin").write_bytes(b"ab"), "train-00000.bin"),
        (lambda root: shutil.rmtree(root / "tokenizer"), "tokenizer"),
        (lambda root: (root / "run").write_text(""), "run"),
    ],
)
def test_command_fails_in_one_line(path, capsys, break_it, word):
    break_it(path.parent)
    assert main(["train", "--config", str(path), "--device", "cpu"]) == 1
    assert_clean_fail(capsys, word)


def test_no_gpu_is_one_line(path, capsys, monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    assert main(["train", "--config", str(path)]) == 1
    assert_clean_fail(capsys, "CUDA")


@pytest.mark.gpu
def test_gpu_runs_repeat_exactly(path, other):
    def gpu_run(p, **options):
        try:
            train(load_config(p), device="cuda", say=lambda line: None, **options)
        finally:
            torch.use_deterministic_algorithms(False)

    gpu_run(path, stop_at=5)
    gpu_run(path)
    gpu_run(other)
    assert_same_result(path, other)

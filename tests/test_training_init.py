"""A run that starts from a trained model's weights (spec: pretraining, Start from a trained
model)."""

from __future__ import annotations

import shutil

import pytest
import torch
import yaml

from dndllm.config_util import ConfigError
from dndllm.training.checkpoints import latest
from dndllm.training.config import TrainingError, load_config, parse_config
from dndllm.training.loop import learning_rate, train
from tests.test_training_run import assert_same_result, rows, run
from tests.training_fixtures import make_run


@pytest.fixture
def first(tmp_path):
    """A finished tiny run whose final checkpoint the second run starts from."""
    path = make_run(tmp_path / "first")
    run(path)
    return path


def _second(tmp_path, first, name="second", **changes):
    start = latest(load_config(first).run_dir)
    return make_run(tmp_path / name, init_from=str(start), **changes)


def test_config_with_and_without_init_from(tmp_path):
    raw = yaml.safe_load(make_run(tmp_path).read_text())
    assert parse_config(raw).init_from is None
    assert str(parse_config({**raw, "init_from": "x/step.pt"}).init_from) == "x/step.pt"
    with pytest.raises(ConfigError, match="init_from"):
        parse_config({**raw, "init_from": 5})


def test_starts_from_the_weights_with_a_fresh_schedule(tmp_path, first):
    second = _second(tmp_path, first)
    run(second, stop_at=1)
    first_end = rows(first, "val")[-1]["losses"]
    second_start = rows(second, "val")[0]
    assert second_start["step"] == 0
    assert second_start["losses"] == pytest.approx(first_end)  # the first run's final model
    step_one = rows(second, "train")[0]
    assert step_one["step"] == 1
    assert step_one["lr"] == pytest.approx(learning_rate(0, load_config(second)))


def test_another_model_shape_is_refused(tmp_path, first):
    second = _second(tmp_path, first)
    model = tmp_path / "second" / "model.yaml"
    model.write_text(yaml.safe_dump({**yaml.safe_load(model.read_text()), "width": 32}))
    with pytest.raises(TrainingError, match="width"):
        run(second)


def test_another_tokenizer_is_refused(tmp_path, first):
    second = _second(tmp_path, first)
    start = load_config(second).init_from
    saved = torch.load(start, weights_only=True)
    saved["identity"]["tokenizer"] = "0" * 64
    torch.save(saved, start)
    with pytest.raises(TrainingError, match="tokenizer"):
        run(second)


def test_missing_or_unreadable_start_is_refused(tmp_path, first):
    missing = make_run(tmp_path / "m", init_from=str(tmp_path / "nothing.pt"))
    with pytest.raises(TrainingError, match="nothing.pt"):
        run(missing)
    bad = tmp_path / "bad.pt"
    bad.write_bytes(b"not a checkpoint")
    with pytest.raises(TrainingError, match="bad.pt"):
        run(make_run(tmp_path / "u", init_from=str(bad)))


def test_stopped_and_continued_equals_uninterrupted(tmp_path, first):
    a, b = _second(tmp_path, first, "a"), _second(tmp_path, first, "b")
    run(a)
    run(b, stop_at=4)
    run(b)
    assert_same_result(a, b)


def test_a_different_start_is_refused_when_continuing(tmp_path, first):
    second = _second(tmp_path, first)
    run(second, stop_at=2)
    start = load_config(second).init_from
    saved = torch.load(start, weights_only=True)
    saved["model"] = {k: v + 1 for k, v in saved["model"].items()}
    torch.save(saved, start)
    with pytest.raises(TrainingError, match="starting checkpoint"):
        run(second)


def test_moving_the_start_file_is_accepted(tmp_path, first):
    second = _second(tmp_path, first)
    run(second, stop_at=2)
    start = load_config(second).init_from
    moved = tmp_path / "moved.pt"
    shutil.copy(start, moved)
    raw = yaml.safe_load(second.read_text())
    second.write_text(yaml.safe_dump({**raw, "init_from": str(moved)}, sort_keys=False))
    run(second)
    assert rows(second, "train")[-1]["step"] == load_config(second).total_steps


def _longer(tmp_path, first, **model_changes):
    second = _second(tmp_path, first)
    model = tmp_path / "second" / "model.yaml"
    model.write_text(yaml.safe_dump({**yaml.safe_load(model.read_text()), **model_changes}))
    return second


def test_a_longer_context_and_another_rotary_base_start_from_the_weights(tmp_path, first):
    old = yaml.safe_load((tmp_path / "first" / "model.yaml").read_text())
    second = _longer(tmp_path, first, context=2 * old["context"], rope_theta=5e5)
    said: list[str] = []
    train(load_config(second), device="cpu", say=said.append, stop_at=1)
    report = "\n".join(said)
    assert f"context {old['context']:,} → {2 * old['context']:,}" in report
    assert "rotary base 10,000 → 500,000" in report


@pytest.mark.parametrize("field", ["width", "layers", "ff_width"])
def test_another_shape_names_the_field(tmp_path, first, field):
    old = yaml.safe_load((tmp_path / "first" / "model.yaml").read_text())
    second = _longer(tmp_path, first, **{field: old[field] * 2})
    with pytest.raises(TrainingError, match=field):
        run(second)


def test_a_start_saved_before_the_rotary_base_setting_is_accepted(tmp_path, first):
    """Old checkpoints hold no rope_theta: read as 10,000."""
    second = _second(tmp_path, first)
    start = load_config(second).init_from
    saved = torch.load(start, weights_only=True)
    del saved["identity"]["model"]["rope_theta"]
    torch.save(saved, start)
    run(second, stop_at=1)


def test_a_run_saved_before_the_rotary_base_setting_continues(tmp_path, first):
    second = _second(tmp_path, first)
    run(second, stop_at=2)
    newest = latest(load_config(second).run_dir)
    saved = torch.load(newest, weights_only=True)
    del saved["identity"]["model"]["rope_theta"]
    torch.save(saved, newest)
    run(second)
    assert rows(second, "train")[-1]["step"] == load_config(second).total_steps

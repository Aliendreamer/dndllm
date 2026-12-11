"""The training config (spec: pretraining, Training run configured by file)."""

import pytest
import yaml

from dndllm.config_util import ConfigError
from dndllm.training.config import load_config
from tests.training_fixtures import CONTEXT, make_run


def test_the_shipped_config_loads():
    cfg = load_config("configs/train/pretrain.yaml")
    assert cfg.game_share == 0.02 and cfg.model.context == 2048
    assert sum(cfg.general.values()) == pytest.approx(1)


def test_steps_follow_from_the_tokens(tmp_path):
    cfg = load_config(make_run(tmp_path))
    assert cfg.step_tokens == 4 * CONTEXT and cfg.total_steps == 12


@pytest.mark.parametrize(
    "field, bad",
    [
        ("model", None),
        ("model", "no/such.yaml"),
        ("run_dir", ""),
        ("seed", -1),
        ("total_tokens", 63),  # less than one step
        ("total_tokens", "2.5B"),
        ("batch_size", 0),
        ("accumulate", 1.5),
        ("lr", 0),
        ("lr", "6e-4"),  # YAML reads this as text
        ("lr", float("nan")),
        ("warmup_steps", 12),  # no steps left to train
        ("warmup_steps", -1),
        ("general", {}),
        ("general", {"fineweb_edu": 0.5}),
        ("general", {"fineweb_edu": 1.0, "gutenberg": 0}),
        ("game", []),
        ("game", "dnd"),
        ("game", ["dnd", "dnd"]),
        ("game", ["fineweb_edu"]),  # in both lists
        ("game_share", 1.5),
        ("game_share", True),
        ("checkpoint_minutes", 0),
        ("milestone_steps", 0),
        ("eval_steps", 0),
        ("eval_windows", 0),
        ("sample_prompts", "Once upon a time"),
        ("sample_prompts", [""]),
        ("sample_tokens", 0),
        ("mlflow_tracking_uri", "http://localhost"),  # without an experiment
        ("mlflow_experiment", "pretraining"),  # without a server
        ("learning_rate", 0.1),  # unknown
    ],
)
def test_bad_value_names_the_field(tmp_path, field, bad):
    path = make_run(tmp_path, **{field: bad})
    with pytest.raises(ConfigError, match=field):
        load_config(path)


def test_missing_field_and_wrong_shape(tmp_path):
    path = make_run(tmp_path)
    raw = yaml.safe_load(path.read_text())
    del raw["lr"]
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError, match="lr"):
        load_config(path)
    path.write_text("- 1")
    with pytest.raises(ConfigError, match="mapping"):
        load_config(path)

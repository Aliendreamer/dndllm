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


def test_the_shipped_stage3_config_loads():
    cfg = load_config("configs/train/instruct.yaml")
    assert cfg.pairs_share == 0.8 and cfg.total_steps == 180
    assert cfg.init_from.name == "step-000001000.pt"
    assert cfg.sample_questions[-1][0] == "Cosmere"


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


# --- pairs settings (spec instruction-tuning: Pairs in the training config; design D6) ---

QUESTION = {"system": "D&D 5e", "edition": "2024", "question": "What is a goblin's AC?"}


def test_pairs_settings_parse(tmp_path):
    path = make_run(
        tmp_path,
        pairs=str(tmp_path / "pairs.parquet"),
        pairs_share=0.8,
        pairs_holdout=0.02,
        sample_questions=[QUESTION, {**QUESTION, "system": "Cosmere", "edition": ""}],
        answer_tokens=30,
    )
    cfg = load_config(path)
    assert cfg.pairs == tmp_path / "pairs.parquet"
    assert (cfg.pairs_share, cfg.pairs_holdout, cfg.answer_tokens) == (0.8, 0.02, 30)
    assert cfg.sample_questions[1] == ("Cosmere", "", "What is a goblin's AC?")


def test_pairs_defaults(tmp_path):
    cfg = load_config(make_run(tmp_path, pairs="p.parquet", pairs_share=1))
    assert cfg.pairs_share == 1.0 and cfg.pairs_holdout == 0.02
    assert cfg.sample_questions == () and cfg.answer_tokens == 40


@pytest.mark.parametrize(
    "field,bad",
    [
        ("pairs_share", 0),
        ("pairs_share", 1.5),
        ("pairs_share", True),
        ("pairs_holdout", 0),
        ("pairs_holdout", 0.6),
        ("sample_questions", "What is a goblin's AC?"),
        ("sample_questions", [{"question": "What?"}]),
        ("sample_questions", [{**QUESTION, "question": ""}]),
        ("sample_questions", [{**QUESTION, "colour": "red"}]),
        ("answer_tokens", 0),
    ],
)
def test_bad_pairs_setting_names_the_field(tmp_path, field, bad):
    raw = {"pairs": "p.parquet", "pairs_share": 0.8, field: bad}
    with pytest.raises(ConfigError, match=field):
        load_config(make_run(tmp_path, **raw))


@pytest.mark.parametrize("field", ["pairs_share", "pairs_holdout", "sample_questions"])
def test_pairs_settings_without_a_pairs_file_are_refused(tmp_path, field):
    value = [QUESTION] if field == "sample_questions" else 0.5
    with pytest.raises(ConfigError, match="pairs"):
        load_config(make_run(tmp_path, **{field: value}))


def test_a_pairs_file_needs_its_share(tmp_path):
    with pytest.raises(ConfigError, match="pairs_share"):
        load_config(make_run(tmp_path, pairs="p.parquet"))


def test_without_pairs_the_result_fields_are_as_before(tmp_path):
    fields = load_config(make_run(tmp_path)).result_fields()
    assert not [key for key in fields if "pairs" in key or "answer" in key or "question" in key]


def test_with_pairs_the_result_fields_hold_the_share_and_holdout_not_the_path(tmp_path):
    cfg = load_config(make_run(tmp_path, pairs="p.parquet", pairs_share=0.8, answer_tokens=9))
    fields = cfg.result_fields()
    assert fields["pairs_share"] == 0.8 and fields["pairs_holdout"] == 0.02
    assert "pairs" not in fields and "answer_tokens" not in fields


def test_another_rotary_base_is_in_the_identity(tmp_path):
    path = make_run(tmp_path)
    model = tmp_path / "model.yaml"
    model.write_text(yaml.safe_dump({**yaml.safe_load(model.read_text()), "rope_theta": 5e5}))
    assert load_config(path).result_fields()["model"]["rope_theta"] == 5e5

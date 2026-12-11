from pathlib import Path

import pytest

from dndllm.config_util import ConfigError
from dndllm.qa.config import load_config, parse_config


def _raw(**changes):
    raw = {
        "dnd_config": "configs/dnd.yaml",
        "cosmere_config": "configs/cosmere.yaml",
        "fivetools_config": "configs/5etools.yaml",
        "out_dir": "data/qa",
        "ollama_url": "http://localhost:11434",
        "model": "ministral-3-text:8b",
        "keep_alive": "10m",
        "seed": 1234,
        "tokens_per_pair": 150,
        "min_pairs": 1,
        "max_pairs": 6,
        "pilot_sample": 50,
    }
    raw.update(changes)
    return raw


def test_repo_config_loads():
    cfg = load_config("configs/qa.yaml")
    assert cfg.model == "ministral-3-text:8b"
    assert (cfg.tokens_per_pair, cfg.min_pairs, cfg.max_pairs) == (150, 1, 6)
    assert cfg.dnd_config == Path("configs/dnd.yaml")
    assert cfg.fivetools_config == Path("configs/5etools.yaml")
    assert cfg.out_dir == Path("data/qa")
    assert cfg.mlflow_tracking_uri == "http://mlflow.pcc.localhost"
    assert cfg.mlflow_experiment_id == "1"


def test_tracing_is_off_unless_configured():
    assert parse_config(_raw()).mlflow_tracking_uri is None


def test_url_trailing_slash_is_dropped():
    assert parse_config(_raw(ollama_url="http://host:11434/")).ollama_url == "http://host:11434"


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"surprise": 1}, "surprise"),
        ({"model": ""}, "model"),
        ({"ollama_url": "ollama:11434"}, "ollama_url"),
        ({"tokens_per_pair": 0}, "tokens_per_pair"),
        ({"min_pairs": 0}, "min_pairs"),
        ({"max_pairs": True}, "max_pairs"),
        ({"min_pairs": 3, "max_pairs": 2}, "max_pairs"),
        ({"pilot_sample": -1}, "pilot_sample"),
        ({"seed": "x"}, "seed"),
        ({"mlflow_tracking_uri": "http://localhost:5000"}, "mlflow_experiment_id"),
        ({"mlflow_experiment_id": "1"}, "mlflow_tracking_uri"),
        ({"mlflow_tracking_uri": "./folder", "mlflow_experiment_id": "1"}, "mlflow_tracking_uri"),
    ],
)
def test_invalid_settings_name_the_field(changes, field):
    with pytest.raises(ConfigError, match=field):
        parse_config(_raw(**changes))


def test_top_level_must_be_a_mapping():
    with pytest.raises(ConfigError, match="mapping"):
        parse_config(["not", "a", "mapping"])


@pytest.mark.parametrize("key", ["dnd_config", "cosmere_config", "fivetools_config"])
def test_every_document_input_is_required(key):
    raw = _raw()
    del raw[key]
    with pytest.raises(ConfigError, match=key):
        parse_config(raw)

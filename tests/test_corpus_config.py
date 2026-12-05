from pathlib import Path

import pytest
import yaml

from dndllm.config_util import ConfigError
from dndllm.corpus.config import load_config

REPO_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "corpus.yaml"


def _write(tmp_path: Path, data: dict) -> Path:
    path = tmp_path / "corpus.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


def _valid() -> dict:
    return yaml.safe_load(REPO_CONFIG.read_text())


def test_repo_config_loads():
    cfg = load_config(REPO_CONFIG)
    assert cfg.target_tokens == 3_000_000_000
    assert set(cfg.sources) == {"fineweb_edu", "cosmopedia", "gutenberg"}
    assert abs(sum(s.share for s in cfg.sources.values()) - 1) < 1e-9
    cosmo = cfg.sources["cosmopedia"]
    assert "auto_math_text" not in cosmo.streams
    assert cosmo.streams["stories"].path == "data/stories"
    assert cfg.sources["gutenberg"].death_year_cutoff == 1955
    assert all(len(s.revision) == 40 for s in cfg.sources.values())


def test_shares_must_sum_to_one(tmp_path):
    data = _valid()
    data["sources"]["gutenberg"]["share"] = 0.3
    with pytest.raises(ConfigError, match="share"):
        load_config(_write(tmp_path, data))


@pytest.mark.parametrize("field", ["target_tokens", "val_tokens", "shard_tokens", "min_chars"])
def test_sizes_must_be_positive(tmp_path, field):
    data = _valid()
    data[field] = 0
    with pytest.raises(ConfigError, match=field):
        load_config(_write(tmp_path, data))


def test_unknown_source_is_rejected(tmp_path):
    data = _valid()
    data["sources"]["wikipedia"] = dict(data["sources"]["gutenberg"])
    with pytest.raises(ConfigError, match="wikipedia"):
        load_config(_write(tmp_path, data))


def test_revision_is_required(tmp_path):
    data = _valid()
    del data["sources"]["cosmopedia"]["revision"]
    with pytest.raises(ConfigError, match="cosmopedia.*revision"):
        load_config(_write(tmp_path, data))


def test_stream_weights_must_be_positive(tmp_path):
    data = _valid()
    data["sources"]["cosmopedia"]["streams"]["stories"]["weight"] = -1
    with pytest.raises(ConfigError, match="stories.*weight"):
        load_config(_write(tmp_path, data))


# cspell:ignore traget
def test_unknown_field_is_rejected(tmp_path):
    data = _valid()
    data["traget_tokens"] = 5
    with pytest.raises(ConfigError, match="traget_tokens"):
        load_config(_write(tmp_path, data))


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (lambda d: d["sources"].__setitem__("x", None) or d.__setitem__("sources", []), "sources"),
        (lambda d: d["sources"]["cosmopedia"].__setitem__("streams", ["a"]), "cosmopedia.streams"),
        (lambda d: d["sources"]["cosmopedia"]["streams"].__setitem__("stories", None), "stories"),
        (lambda d: d.__setitem__("seed", "abc"), "seed"),
        (lambda d: d.__setitem__("target_tokens", 1.5), "target_tokens"),
        (lambda d: d["sources"]["gutenberg"].__setitem__("locc_prefixes", "PR"), "locc_prefixes"),
        (lambda d: d["sources"]["gutenberg"].__setitem__("death_year_cutoff", 1955.5),
         "death_year_cutoff"),
        (lambda d: d["sources"]["fineweb_edu"].__setitem__("revision", "main"), "revision"),
        (lambda d: d["sources"]["fineweb_edu"].__setitem__("share", "0.7"), "share"),
    ],
)
def test_wrong_types_name_the_field(tmp_path, change, field):
    data = _valid()
    change(data)
    with pytest.raises(ConfigError, match=field):
        load_config(_write(tmp_path, data))

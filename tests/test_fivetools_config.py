"""5etools config: every field is validated and errors name it (spec: source mapping)."""

from __future__ import annotations

from pathlib import Path

import pytest

from dndllm.config_util import ConfigError
from dndllm.fivetools.config import parse_config
from tests.fivetools_fixtures import make_raw


def test_valid_config(tmp_path: Path) -> None:
    cfg = parse_config(make_raw(tmp_path))
    assert [s.id for s in cfg.sources] == ["TB", "XB", "CoS", "NEW"]
    assert cfg.sources[1].skip and not cfg.sources[0].skip
    assert cfg.sources[3].title == "Brand New" and cfg.sources[0].title == ""
    assert cfg.max_tokens == 120


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"colour": 1}, "colour"),
        ({"max_tokens": 0}, "max_tokens"),
        ({"val_fraction": 0.7}, "val_fraction"),
        ({"sources": []}, "sources"),
        ({"sources": [{"id": "TB", "setting": "Multiverse", "book_kind": "novel"}]}, "book_kind"),
        ({"sources": [{"id": "TB", "book_kind": "supplement"}]}, "setting"),
        ({"sources": [{"id": "TB", "setting": "Multiverse"}]}, "book_kind"),
        ({"sources": [{"id": "TB", "skip": ""}]}, "skip"),
        ({"sources": [{"id": "TB", "skip": "x", "setting": "Multiverse"}]}, "setting"),
        ({"sources": [{"setting": "Multiverse", "book_kind": "core"}]}, "id"),
        (
            {"sources": [{"id": "TB", "skip": "a"}, {"id": "TB", "skip": "b"}]},
            "TB",
        ),
    ],
)
def test_invalid_config_names_the_field(tmp_path: Path, change: dict, field: str) -> None:
    with pytest.raises(ConfigError, match=field):
        parse_config(make_raw(tmp_path, **change))

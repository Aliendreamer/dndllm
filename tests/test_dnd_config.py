from pathlib import Path

import pytest
import yaml

from dndllm.config_util import ConfigError
from dndllm.dnd.config import load_config, parse_config
from tests.dnd_fixtures import config_dict

REPO_CONFIG = Path(__file__).resolve().parents[1] / "configs" / "dnd.yaml"


def test_repo_config_maps_every_real_book():
    cfg = load_config(REPO_CONFIG)
    files = {b.file for b in cfg.books}
    assert len(files) == 21
    skipped = {b.file for b in cfg.books if b.skip}
    assert skipped == {"system-reference-document.json", "dragonborn-slice.json"}
    by_file = {b.file: b for b in cfg.books}
    assert by_file["phb24.json"].title == "Player's Handbook"
    assert by_file["phb24.json"].book_kind == "core"
    assert by_file["erlw.json"].setting == "Eberron"
    assert by_file["xge.json"].book_kind == "supplement"
    assert by_file["xge.json"].setting == "Multiverse"
    assert cfg.val_fraction == 0.02 and cfg.quiz_fraction == 0.05
    assert str(cfg.out_dir) == "data/dnd"


def test_fixture_config_parses(tmp_path):
    cfg = parse_config(config_dict(tmp_path / "src", tmp_path / "out"))
    assert [b.file for b in cfg.books][:2] == ["core24.json", "core14.json"]
    assert cfg.books[3].skip


def _bad(tmp_path, change):
    data = config_dict(tmp_path / "src", tmp_path / "out")
    change(data)
    return data


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (lambda d: d.__setitem__("colour", 1), "colour"),
        (lambda d: d["books"][0].__setitem__("book_kind", "adventure"), "book_kind"),
        (lambda d: d["books"][0].pop("title"), "title"),
        (lambda d: d["books"][2].pop("setting"), "setting"),
        (lambda d: d["books"][0].__setitem__("extra", 1), "extra"),
        (lambda d: d["books"][3].__setitem__("title", "SRD"), "title"),
        (lambda d: d.__setitem__("val_fraction", 0.6), "val_fraction"),
        (lambda d: d.__setitem__("quiz_fraction", 0), "quiz_fraction"),
        (lambda d: d.__setitem__("seed", "x"), "seed"),
        (lambda d: d["books"].append(dict(d["books"][0])), "core24.json"),
        (lambda d: d.__setitem__("books", []), "books"),
        (lambda d: d["books"][0].pop("file"), "file"),
    ],
)
def test_invalid_config_names_the_field(tmp_path, change, field):
    with pytest.raises(ConfigError, match=field):
        parse_config(_bad(tmp_path, change))


def test_yaml_errors_are_config_errors(tmp_path):
    bad = tmp_path / "dnd.yaml"
    bad.write_text("books: [unclosed\n")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(bad)
    bad.write_text(yaml.safe_dump(["a", "list"]))
    with pytest.raises(ConfigError, match="mapping"):
        load_config(bad)

import copy

import pytest
import yaml

from dndllm.config_util import ConfigError
from dndllm.cosmere.config import HeadingRule, load_config, parse_config
from tests.cosmere_fixtures import config_dict


def _raw(tmp_path):
    return config_dict(tmp_path / "src", tmp_path / "out")


def test_repo_config_loads_and_maps_all_19_books():
    cfg = load_config("configs/cosmere.yaml")
    mapped = [b for b in cfg.books if not b.skip]
    assert len(mapped) == 19
    assert {b.setting for b in mapped} == {"Stormlight", "Mistborn", "none"}
    assert len({b.key for b in mapped}) == 19
    assert cfg.val_fraction == 0.02 and cfg.quiz_fraction == 0.05
    assert cfg.max_tokens == 1500 and cfg.cut_levels == 3


def test_fixture_config_parses(tmp_path):
    cfg = parse_config(_raw(tmp_path))
    assert [b.key for b in cfg.books] == ["alpha", "beta"]
    assert cfg.headings[-1] == HeadingRule(level=4, min_size=11.5, font="Bold")
    assert cfg.skip_titles == ("contents", "index", "credits")


def test_heading_rules_are_tried_largest_first(tmp_path):
    raw = _raw(tmp_path)
    raw["headings"] = list(reversed(raw["headings"]))
    assert [h.min_size for h in parse_config(raw).headings] == [20, 17, 15.5, 11.5]


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (lambda d: d.__setitem__("colour", "red"), "colour"),
        (lambda d: d["books"][0].pop("title"), "title"),
        (lambda d: d["books"][0].pop("setting"), "setting"),
        (lambda d: d["books"][0].__setitem__("book_kind", "poster"), "book_kind"),
        (lambda d: d["books"][1].__setitem__("file", "alpha.pdf"), "listed twice"),
        (lambda d: d["books"][1].__setitem__("key", "alpha"), "key alpha"),
        (lambda d: d["books"][0].__setitem__("key", "Alpha Book"), "key"),
        (lambda d: d.__setitem__("val_fraction", 0.6), "val_fraction"),
        (lambda d: d.__setitem__("cut_levels", 5), "cut_levels"),
        (lambda d: d.__setitem__("max_tokens", 0), "max_tokens"),
        (lambda d: d["headings"].append({"level": 9, "min_size": 3}), "level"),
        (lambda d: d["headings"].append({"level": 2}), "min_size"),
        (lambda d: d.__setitem__("skip_titles", "Contents"), "skip_titles"),
    ],
)
def test_invalid_field_is_named(tmp_path, change, field):
    raw = copy.deepcopy(_raw(tmp_path))
    change(raw)
    with pytest.raises(ConfigError, match=field):
        parse_config(raw)


def test_skipped_book_needs_only_a_reason(tmp_path):
    raw = _raw(tmp_path)
    raw["books"][1] = {"file": "general/beta.pdf", "skip": "not needed"}
    assert parse_config(raw).books[1].skip == "not needed"


def test_bad_yaml_is_reported(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("books: [unclosed\n")
    with pytest.raises(ConfigError, match="YAML"):
        load_config(bad)
    bad.write_text(yaml.safe_dump(["a", "list"]))
    with pytest.raises(ConfigError, match="mapping"):
        load_config(bad)

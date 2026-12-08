"""5etools entries: their sources, copies and selection (spec: Entry documents, Copied entries)."""

from __future__ import annotations

from pathlib import Path

import pytest

from dndllm.documents import BuildError
from dndllm.fivetools.build import read_index
from dndllm.fivetools.entries import (
    check_entry_sources,
    entry_sources,
    read_canonical,
    read_entries,
    select_entries,
)
from tests.fivetools_fixtures import make_config, make_tree


@pytest.fixture
def tree(tmp_path: Path):
    make_tree(tmp_path)
    cfg = make_config(tmp_path)
    return cfg, entry_sources(cfg, read_index(cfg.source_dir)), read_entries(cfg.source_dir)


def test_entries_are_read_by_kind(tree) -> None:
    _, _, entries = tree
    assert {k: len(v) for k, v in entries.items()} == {"monster": 12, "spell": 2, "item": 5}


def test_an_alias_takes_its_sources_mapping(tree) -> None:
    _, sources, _ = tree
    assert sources["TBX"] == sources["TB"]
    assert (sources["TB"].setting, sources["TB"].title, sources["TB"].edition) == (
        "Multiverse",
        "Test Book",
        "2014",
    )
    assert sources["NEW"].title == "Brand New" and sources["NEW"].edition == "2024"
    assert sources["XB"].skip and sources["HB"].skip
    assert (sources["MCX"].title, sources["MCX"].edition) == ("Monster Collection", "2014")


def test_sources_keep_the_config_order(tree) -> None:
    _, sources, _ = tree
    order = [sources[s].order for s in ("TB", "XB", "CoS", "NEW", "MCX", "HB")]
    assert order == sorted(order)


def test_an_unlisted_entry_source_stops_the_build(tree) -> None:
    _, sources, entries = tree
    entries["monster"].append({"name": "Stray", "source": "ZZZ"})
    with pytest.raises(BuildError, match="ZZZ"):
        check_entry_sources(entries, sources)


def test_listed_entry_sources_pass(tree) -> None:
    _, sources, entries = tree
    check_entry_sources(entries, sources)


def _selected(tree):
    cfg, sources, entries = tree
    return select_entries(entries, sources, read_canonical(cfg.dnd_config))


def test_canonical_names_by_kind_and_edition(tree) -> None:
    cfg, _, _ = tree
    assert read_canonical(cfg.dnd_config) == {
        ("monster", "goblin", "2014"),
        ("spell", "fireball", "2014"),
    }


def test_kept_entries_in_config_order(tree) -> None:
    kept, _ = _selected(tree)
    names = [(e.kind, e.data["name"], e.source.id) for e in kept]
    assert names == [
        ("monster", "Test Beast", "TB"),
        ("monster", "Alias Beast", "TB"),
        ("monster", "Strahd Brute", "CoS"),
        ("monster", "Goblin", "NEW"),
        ("monster", "Collection Beast", "MCX"),
        ("spell", "Test Bolt", "TB"),
        ("item", "Test Sword", "TB"),
        ("item", "Test Plate", "TB"),
        ("item", "Test Amulet", "TB"),
        ("item", "Test Kit", "TB"),
    ]


def test_skips_are_counted_by_kind_and_reason(tree) -> None:
    _, counts = _selected(tree)
    assert counts["monster"] == {
        "kept": 5,
        "skipped source": 2,
        "in canonical": 1,
        "duplicate entry": 1,
        "template copy": 1,
        "missing base": 1,
        "unknown change": 1,
    }
    assert counts["spell"] == {"kept": 1, "skipped source": 1}
    assert counts["item"] == {"kept": 4, "skipped source": 1}


def test_a_copy_is_resolved_and_the_2024_goblin_kept(tree) -> None:
    kept, _ = _selected(tree)
    brute = next(e for e in kept if e.data["name"] == "Strahd Brute")
    assert [a["name"] for a in brute.data["action"]] == ["Club", "Bite"]
    assert brute.data["trait"][0]["entries"] == ["The strahd brute sees in dim light."]
    goblin = next(e for e in kept if e.data["name"] == "Goblin")
    assert goblin.source.edition == "2024"


def test_spells_carry_their_classes(tree) -> None:
    kept, _ = _selected(tree)
    bolt = next(e for e in kept if e.kind == "spell")
    assert bolt.data["classes"] == ["Wizard"]

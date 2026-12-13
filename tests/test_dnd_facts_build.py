"""The D&D build with facts blocks and book tables (dnd-structured-facts tasks 2, 3)."""

from __future__ import annotations

import json

import pytest

from dndllm.dnd.build import build_documents, collect_documents
from dndllm.dnd.config import parse_config
from tests.dnd_fixtures import add_facts_book, config_dict, make_canonical_folder


@pytest.fixture
def canonical(tmp_path):
    return make_canonical_folder(tmp_path / "canonical")


def _cfg(canonical, tmp_path):
    return parse_config(config_dict(canonical, tmp_path / "out"))


def test_class_gets_facts_and_its_book_table_once(canonical, tmp_path):
    add_facts_book(canonical)
    docs, report = collect_documents(_cfg(canonical, tmp_path))
    rogue = next(d for d in docs if d["id"] == "core24.class.rogue")["text"]
    assert rogue.endswith(
        "Facts:\nHit Die: d8\nSaving Throws: Dexterity, Intelligence\n"
        "Rogue\nLevel | Sneak Attack\n5 | 3d6"
    )
    assert "Rogues rely on skill and stealth." in rogue.split("Facts:")[0]
    assert rogue.count("3d6") == 1  # the book table replaces the class table groups
    assert report.facts == {"Class": 1, "Weapon": 1}
    assert report.tables == {"owned": 1, "standalone": 1}


def test_duplicates_are_found_on_the_page_text_alone(canonical, tmp_path):
    add_facts_book(canonical)
    docs, report = collect_documents(_cfg(canonical, tmp_path))
    assert "core24.class.twin" not in {d["id"] for d in docs}
    assert report.drops["duplicate"] == 2  # the fixture's rule copy and the twin


def test_weapon_named_from_the_item_types_table(canonical, tmp_path):
    add_facts_book(canonical)
    docs, _ = collect_documents(_cfg(canonical, tmp_path))
    axe = next(d for d in docs if d["id"] == "core24.weapon.battleaxe")["text"]
    assert axe.endswith("Axe\n\nFacts:\nMelee Weapon\nDamage: 1d8 slashing\nCost: 10 gp")


def test_standalone_table_document(canonical, tmp_path):
    add_facts_book(canonical)
    docs, _ = collect_documents(_cfg(canonical, tmp_path))
    by_id = {d["id"]: d for d in docs}
    trinkets = by_id["core24.table.trinkets"]
    assert trinkets["text"] == (
        "D&D 5e (2024) · Player's Handbook · Table: Trinkets\n\n"
        "Trinkets\nd100 | Trinket\n1 | a bell"
    )
    assert (trinkets["type"], trinkets["name"], trinkets["page"]) == ("Table", "Trinkets", 0)
    assert trinkets["edition"] == "2024" and trinkets["book"] == "XPHB"
    assert "core24.table.item-types" not in by_id  # a lookup, not a document
    assert "core24.table.rogue" not in by_id  # owned by the Rogue


def test_unrenderable_values_are_counted(canonical, tmp_path):
    add_facts_book(canonical)
    path = canonical / "core24.json"
    data = json.loads(path.read_text())
    data["entities"][-1]["fields"]["weight"] = 3
    data["entities"][-3]["fields"]["hd"] = "eight"
    path.write_text(json.dumps(data))
    _, report = collect_documents(_cfg(canonical, tmp_path))
    assert report.unrendered == {"field:hd": 1}


def test_existing_documents_and_holdouts_are_unchanged(canonical, tmp_path):
    cfg = _cfg(canonical, tmp_path)
    before = {d["id"]: d for d in build_documents(cfg).docs}
    add_facts_book(canonical)
    after = {d["id"]: d for d in build_documents(cfg).docs}
    for doc_id, doc in before.items():
        assert after[doc_id]["text"] == doc["text"]
        assert after[doc_id]["holdout"] == doc["holdout"]
    new = set(after) - set(before)
    assert new == {"core24.class.rogue", "core24.weapon.battleaxe", "core24.table.trinkets"}
    assert all(after[i]["holdout"] for i in new)


def test_table_of_a_dropped_owner_stands_alone(canonical, tmp_path):
    add_facts_book(canonical)
    path = canonical / "core24.json"
    data = json.loads(path.read_text())
    rogue = next(e for e in data["entities"] if e["id"] == "core24.class.rogue")
    rogue["canonicalText"] = ""  # dropped as empty
    path.write_text(json.dumps(data))
    docs, report = collect_documents(_cfg(canonical, tmp_path))
    by_id = {d["id"]: d for d in docs}
    assert by_id["core24.table.rogue"]["type"] == "Table"
    assert report.tables == {"standalone": 2}


def test_entity_without_a_type_is_a_build_error(canonical, tmp_path):
    from dndllm.documents import BuildError

    path = canonical / "core24.json"
    data = json.loads(path.read_text())
    del data["entities"][0]["type"]
    path.write_text(json.dumps(data))
    with pytest.raises(BuildError, match="core24.spell.frost-burst has no 'type' field"):
        collect_documents(_cfg(canonical, tmp_path))

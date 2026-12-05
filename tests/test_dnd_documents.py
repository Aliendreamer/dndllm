import json

import pytest

from dndllm.dnd.build import BuildError, collect_documents
from dndllm.dnd.config import parse_config
from tests.dnd_fixtures import config_dict, make_canonical_folder


@pytest.fixture
def cfg(tmp_path):
    return parse_config(
        config_dict(make_canonical_folder(tmp_path / "canonical"), tmp_path / "out")
    )


def _by_id(cfg):
    docs, _ = collect_documents(cfg)
    return {d["id"]: d for d in docs}


def test_drops_are_counted_by_reason(cfg):
    docs, report = collect_documents(cfg)
    ids = {d["id"] for d in docs}
    assert "core24.lore.trimmed" not in ids and "core24.item.blank" not in ids
    assert "core14.rule.campfire-copy" not in ids  # same body as the core24 rule, built earlier
    assert report.drops == {"declined": 1, "empty": 1, "duplicate": 1}
    assert report.skipped == {
        "srd.json": "no page text; duplicates the core books",
        "slice.json": "empty",
    }


def test_accepted_entity_with_failed_checks_is_kept_and_tagged(cfg):
    doc = _by_id(cfg)["core24.rule.campfire"]
    assert doc["checks_failed"] == ["text-complete"]
    assert _by_id(cfg)["core24.spell.frost-burst"]["checks_failed"] == []


def test_header_for_a_2024_spell(cfg):
    text = _by_id(cfg)["core24.spell.frost-burst"]["text"]
    assert text.startswith(
        "D&D 5e (2024) · Player's Handbook · Spell: Frost Burst\n\nFrost Burst\n"
    )


def test_header_uses_readable_type_labels_and_clean_names(cfg):
    docs = _by_id(cfg)
    assert (
        docs["core14.magicitem.lamp"]["text"].split("\n")[0]
        == "D&D 5e (2014) · Player's Handbook · Magic Item: Lamp of Embers"
    )
    assert (
        docs["core24.condition.chilled"]["text"].split("\n")[0]
        == "D&D 5e (2024) · Player's Handbook · Condition: Chilled"
    )


def test_header_of_a_setting_book_has_no_edition(cfg):
    text = _by_id(cfg)["setting14.lore.glass-coast"]["text"]
    assert text.startswith("D&D 5e · Glass Coast Guide · Lore: The Glass Coast\n\n")


def test_core_books_keep_their_edition(cfg):
    docs = _by_id(cfg)
    assert docs["core24.spell.frost-burst"]["edition"] == "2024"
    assert docs["core14.spell.frost-burst"]["edition"] == "2014"
    assert docs["core14.spell.frost-burst"]["source_edition"] == "2014"


def test_metadata_of_one_document(cfg):
    doc = _by_id(cfg)["setting14.lore.glass-coast"]
    assert {
        k: doc[k]
        for k in (
            "source",
            "system",
            "edition",
            "source_edition",
            "setting",
            "book_kind",
            "book",
            "book_title",
            "type",
            "name",
            "page",
        )
    } == {
        "source": "dnd",
        "system": "D&D 5e",
        "edition": "both",
        "source_edition": "2014",
        "setting": "Glass Coast",
        "book_kind": "setting",
        "book": "GCG",
        "book_title": "Glass Coast Guide",
        "type": "Lore",
        "name": "The Glass Coast",
        "page": 1,
    }
    assert doc["est_tokens"] == -(-len(doc["text"]) // 4)
    assert len(doc["sha1"]) == 40


def test_body_is_cleaned(cfg):
    body = _by_id(cfg)["core24.spell.frost-burst"]["text"]
    assert "half as much damage on a successful one." in body


def test_documents_follow_the_config_book_order(cfg):
    docs, _ = collect_documents(cfg)
    books = [d["book"] for d in docs]
    assert books == sorted(books, key=["XPHB", "PHB", "GCG"].index)


def test_unmapped_book_file_is_an_error(cfg):
    (cfg.source_dir / "newbook.json").write_text(json.dumps({"book": {}, "entities": []}))
    with pytest.raises(BuildError, match="newbook.json"):
        collect_documents(cfg)


def test_mapped_file_missing_from_the_folder_is_an_error(cfg):
    (cfg.source_dir / "setting14.json").unlink()
    with pytest.raises(BuildError, match="setting14.json"):
        collect_documents(cfg)


def test_missing_source_folder_is_an_error(tmp_path):
    cfg = parse_config(config_dict(tmp_path / "nowhere", tmp_path / "out"))
    with pytest.raises(BuildError, match="nowhere"):
        collect_documents(cfg)


def test_book_file_that_is_not_valid_json_is_an_error(cfg):
    (cfg.source_dir / "core14.json").write_text("{ not json")
    with pytest.raises(BuildError, match="core14.json"):
        collect_documents(cfg)


def test_entity_missing_a_field_is_an_error_naming_it(cfg):
    path = cfg.source_dir / "core14.json"
    data = json.loads(path.read_text())
    del data["entities"][0]["name"]
    path.write_text(json.dumps(data))
    with pytest.raises(BuildError, match=r"core14\.json.*core14\.spell\.frost-burst.*name"):
        collect_documents(cfg)


def test_the_same_id_in_two_books_is_an_error(cfg):
    path = cfg.source_dir / "setting14.json"
    data = json.loads(path.read_text())
    data["entities"][0]["id"] = "core14.lore.guild"
    path.write_text(json.dumps(data))
    with pytest.raises(BuildError, match="core14.lore.guild"):
        collect_documents(cfg)

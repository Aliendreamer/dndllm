"""Entry documents in the 5etools build (spec: Entry documents, Document metadata, Entry fields,
Hold-out sets, Build report)."""

from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from dndllm.documents import QUIZ, VAL
from dndllm.fivetools.build import build_documents
from dndllm.fivetools.files import FIELDS
from dndllm.fivetools.report import format_build
from tests.fivetools_fixtures import make_config, make_tree, monster


@pytest.fixture
def built(tmp_path: Path):
    make_tree(tmp_path)
    cfg = make_config(tmp_path)
    return cfg, build_documents(cfg)


def _docs(cfg) -> dict[str, dict]:
    rows = pq.read_table(cfg.out_dir / "documents.parquet").to_pylist()
    rows += pq.read_table(cfg.out_dir / "validation.parquet").to_pylist()
    return {r["id"]: r for r in rows}


def _fields(cfg) -> dict[str, dict]:
    lines = (cfg.out_dir / FIELDS).read_text().splitlines()
    return {row["id"]: row["fields"] for row in map(json.loads, lines)}


def test_entry_documents_and_their_metadata(built) -> None:
    cfg, _ = built
    docs = _docs(cfg)
    beast = docs["TB/Bestiary › Test Beast"]
    assert beast["text"].startswith("D&D 5e · Test Book · Bestiary › Test Beast\n\nMedium humanoid")
    assert (beast["type"], beast["book_kind"], beast["book"], beast["name"]) == (
        "Monster",
        "bestiary",
        "TB",
        "Test Beast",
    )
    assert (beast["setting"], beast["edition"], beast["source_edition"]) == (
        "Multiverse",
        "both",
        "2014",
    )
    goblin = docs["NEW/Bestiary › Goblin"]
    assert goblin["book_title"] == "Brand New" and goblin["source_edition"] == "2024"
    assert docs["CoS/Bestiary › Strahd Brute"]["setting"] == "Ravenloft"
    assert docs["MCX/Bestiary › Collection Beast"]["book_title"] == "Monster Collection"
    bolt = docs["TB/Spells › Test Bolt"]
    assert (bolt["type"], bolt["book_kind"]) == ("Spell", "spells")


def test_item_types(built) -> None:
    cfg, _ = built
    docs = _docs(cfg)
    types = {
        name: docs[f"TB/Items › {name}"]["type"]
        for name in ("Test Sword", "Test Plate", "Test Amulet", "Test Kit")
    }
    assert types == {
        "Test Sword": "Weapon",
        "Test Plate": "Armor",
        "Test Amulet": "MagicItem",
        "Test Kit": "Item",
    }
    assert {docs[f"TB/Items › {n}"]["book_kind"] for n in types} == {"items"}


def test_skipped_entries_have_no_document(built) -> None:
    cfg, _ = built
    names = {d["name"] for d in _docs(cfg).values() if d["type"] != "Section"}
    assert not names & {
        "Base Brute",
        "Templated Brute",
        "Lost Brute",
        "Odd Brute",
        "Homebrew Beast",
    }
    assert "CoS/Bestiary › Goblin" not in _docs(cfg)


def test_fields_are_stored_by_document_id(built) -> None:
    cfg, _ = built
    fields = _fields(cfg)
    entry_ids = {i for i, d in _docs(cfg).items() if d["type"] != "Section"}
    assert set(fields) == entry_ids
    beast = fields["TB/Bestiary › Test Beast"]
    assert (beast["ac"], beast["hp"], beast["cr"]) == (
        [12],
        {"average": 13, "formula": "3d8"},
        "1/4",
    )
    assert not {"name", "source", "page", "_copy"} & beast.keys()
    assert fields["TB/Spells › Test Bolt"]["classes"] == ["Wizard"]


def test_rebuild_is_byte_identical(built) -> None:
    cfg, _ = built
    first = {p.name: p.read_bytes() for p in cfg.out_dir.iterdir()}
    build_documents(cfg)
    assert {p.name: p.read_bytes() for p in cfg.out_dir.iterdir()} == first


def test_sections_keep_their_sets_when_entries_join(tmp_path: Path) -> None:
    make_tree(tmp_path)
    for path in (tmp_path / "5etools" / "bestiary").iterdir():  # a build from before entries
        if path.name != "index.json":
            path.write_text(json.dumps({"monster": []}))
    cfg = make_config(tmp_path)
    build_documents(cfg)
    before = json.loads((cfg.out_dir / "holdout.json").read_text())["assignments"]
    make_tree(tmp_path / "again")
    for path in (tmp_path / "again" / "5etools" / "bestiary").iterdir():
        (tmp_path / "5etools" / "bestiary" / path.name).write_bytes(path.read_bytes())
    build_documents(cfg)
    after = json.loads((cfg.out_dir / "holdout.json").read_text())["assignments"]
    assert {k: after[k] for k in before} == before
    assert any(k.startswith("TB/Bestiary") for k in after.keys() - before.keys())


def test_entries_are_drawn_for_both_sets(tmp_path: Path) -> None:
    make_tree(tmp_path)
    cfg = make_config(tmp_path, val_fraction=0.3, quiz_fraction=0.3)
    result = build_documents(cfg)
    sets = {d["holdout"] for d in result.docs if d["type"] != "Section"}
    assert {VAL, QUIZ} <= sets


def test_report_counts_entries(built) -> None:
    cfg, result = built
    report = format_build(result, str(cfg.out_dir))
    assert "entries (monster, spell, item):" in report
    assert (
        "    monster  kept 5, skipped source 2, in canonical 1, duplicate entry 1, "
        "template copy 1, unknown change 1, missing base 1" in report
    )
    assert "    spell    kept 1, skipped source 1" in report


def test_an_entry_with_a_warning_never_goes_to_quiz(tmp_path: Path) -> None:
    make_tree(tmp_path)
    warned = [
        monster(f"Odd Beast {n}", "TB", trait=[{"name": "Odd", "entries": ["{@bogus tag}"]}])
        for n in range(20)
    ]
    path = tmp_path / "5etools" / "bestiary" / "bestiary-tb.json"
    path.write_text(json.dumps({"monster": warned}))
    result = build_documents(make_config(tmp_path, quiz_fraction=0.4))
    odd = [d for d in result.docs if d["name"].startswith("Odd Beast")]
    assert len(odd) == 20 and all(d["checks_failed"] for d in odd)
    assert all(d["holdout"] != QUIZ for d in odd)

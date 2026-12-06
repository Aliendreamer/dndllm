"""Synthetic documents, canonical entities and configs for offline Q&A tests.

All text and names are invented: the real books are copyrighted and never used by tests.
Documents have the shared document schema; D&D entity fields use the real canonical
(5etools-style) shapes.
"""

# cspell:ignore Tavren Velmoor

from __future__ import annotations

import json
from pathlib import Path

import yaml

from dndllm.documents import DOCUMENTS, VAL, VALIDATION, write_table
from dndllm.text import est_tokens, text_sha1
from tests import cosmere_fixtures
from tests.dnd_fixtures import MONSTER, RULE, SPELL_2014, SPELL_2024

COSMERE_RULES = (
    "Gaining Advantage\n"
    "When you spend 2 focus before a test, you gain an advantage on it. "
    "A character with Stormlight can heal 1d4 health at the start of each round.\n"
    "Tavren used this trick in the chasms of the Broken Fields."
)
COSMERE_LORE = (
    "The city of Velmoor sits in a narrow cleft between two cliffs. "
    "Its palace holds the Conclave, where scholars study the old records."
)

GOAT_FIELDS = {
    "size": ["M"],
    "type": "beast",
    "alignment": ["U"],
    "ac": [12],
    "hp": {"average": 13, "formula": "2d8 + 4"},
    "speed": {"walk": 40, "climb": 30},
    "str": 14,
    "dex": 14,
    "con": 14,
    "int": 2,
    "wis": 11,
    "cha": 5,
    "cr": "1/4",
}
FROST_FIELDS_2024 = {
    "level": 2,
    "school": "V",
    "time": [{"number": 1, "unit": "action"}],
    "range": {"type": "point", "distance": {"type": "feet", "amount": 60}},
    "components": {"v": True, "s": True, "m": "a chip of blue glass"},
    "duration": [{"type": "instant"}],
    "ritual": False,
    "concentration": False,
    "classes": ["Druid", "Wizard"],
    "entries": ["(free text)"],
}


def doc(
    doc_id: str,
    body: str,
    *,
    system: str = "D&D 5e",
    edition: str = "2024",
    book: str = "XPHB",
    book_title: str = "Player's Handbook",
    setting: str = "Multiverse",
    etype: str = "Monster",
    name: str = "",
    holdout: str = "train",
) -> dict:
    name = name or body.split("\n", 1)[0]
    tag = f"{system} ({edition})" if edition and edition != "both" else system
    text = f"{tag} · {book_title} · {etype}: {name}\n\n{body}"
    return {
        "id": doc_id,
        "source": "cosmere" if system == "Cosmere" else "dnd",
        "text": text,
        "est_tokens": est_tokens(text),
        "sha1": text_sha1(text).hex(),
        "system": system,
        "edition": edition,
        "source_edition": edition,
        "setting": setting,
        "book_kind": "core",
        "book": book,
        "book_title": book_title,
        "type": etype,
        "name": name,
        "page": 1,
        "checks_failed": [],
        "holdout": holdout,
    }


def dnd_docs() -> list[dict]:
    return [
        doc("xphb.goat", MONSTER),
        doc("xphb.frost", SPELL_2024, etype="Spell"),
        doc("phb.frost", SPELL_2014, edition="2014", book="PHB", etype="Spell", holdout="quiz"),
        doc("xphb.campfire", RULE, etype="Rule", holdout="val"),
        doc("xphb.orphan", RULE.replace("Campfire", "Lantern"), etype="Rule"),
    ]


def cosmere_docs() -> list[dict]:
    common = {"system": "Cosmere", "edition": "", "setting": "Stormlight", "etype": "Section"}
    return [
        doc("alpha.rules", COSMERE_RULES, book="alpha", book_title="Alpha Handbook", **common),
        doc("alpha.lore", COSMERE_LORE, book="alpha", book_title="Alpha Handbook", **common),
        doc(
            "alpha.secret",
            COSMERE_LORE.replace("Velmoor", "Oren Harbor"),
            book="alpha",
            book_title="Alpha Handbook",
            holdout="val",
            **common,
        ),
    ]


def write_docs(out_dir: Path, docs: list[dict]) -> None:
    """Both document files, the way a document build writes them."""
    out_dir.mkdir(parents=True, exist_ok=True)
    write_table(out_dir / DOCUMENTS, [d for d in docs if d["holdout"] != VAL])
    write_table(out_dir / VALIDATION, [d for d in docs if d["holdout"] == VAL])


def _entity(eid: str, etype: str, name: str, fields: dict) -> dict:
    return {"id": eid, "type": etype, "name": name, "canonicalText": "x", "fields": fields}


def write_canonical(folder: Path) -> Path:
    """Two mapped books with fields for some documents, and a skipped book."""
    folder.mkdir(parents=True, exist_ok=True)
    books = {
        "core24.json": [
            _entity("xphb.goat", "Monster", "Cave Goat", GOAT_FIELDS),
            _entity("xphb.frost", "Spell", "Frost Burst", FROST_FIELDS_2024),
            _entity("xphb.campfire", "Rule", "Resting by a Campfire", {"entries": ["x"]}),
        ],
        "core14.json": [_entity("phb.frost", "Spell", "Frost Burst", {"level": 2, "school": "V"})],
        "srd.json": [_entity("xphb.orphan", "Rule", "Orphan", {"entries": ["x"]})],
    }
    for name, entities in books.items():
        (folder / name).write_text(json.dumps({"entities": entities}))
    return folder


def write_setup(root: Path, **qa_changes) -> Path:
    """Canonical files, both document builds and the three configs; returns the qa config path."""
    canonical = write_canonical(root / "canonical")
    dnd_out, cosmere_out = root / "dnd", root / "cosmere"
    write_docs(dnd_out, dnd_docs())
    write_docs(cosmere_out, cosmere_docs())
    dnd_cfg = {
        "source_dir": str(canonical),
        "out_dir": str(dnd_out),
        "seed": 1,
        "val_fraction": 0.02,
        "quiz_fraction": 0.05,
        "books": [
            {
                "file": "core24.json",
                "title": "Player's Handbook",
                "setting": "Multiverse",
                "book_kind": "core",
            },
            {
                "file": "core14.json",
                "title": "Player's Handbook",
                "setting": "Multiverse",
                "book_kind": "core",
            },
            {"file": "srd.json", "skip": "fixture"},
        ],
    }
    (root / "dnd.yaml").write_text(yaml.safe_dump(dnd_cfg, sort_keys=False))
    cosmere_fixtures.write_config(root / "cosmere.yaml", root / "pdfs", cosmere_out)
    qa = {
        "dnd_config": str(root / "dnd.yaml"),
        "cosmere_config": str(root / "cosmere.yaml"),
        "out_dir": str(root / "qa"),
        "ollama_url": "http://localhost:1",
        "model": "fake-model",
        "keep_alive": "1m",
        "seed": 7,
        "tokens_per_pair": 50,
        "min_pairs": 1,
        "max_pairs": 3,
        "pilot_sample": 4,
        **qa_changes,
    }
    (root / "qa.yaml").write_text(yaml.safe_dump(qa, sort_keys=False))
    return root / "qa.yaml"

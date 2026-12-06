"""5etools sources → documents, hold-out sets and report (spec: dnd-5etools-documents)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from dndllm.documents import BuildError
from dndllm.fivetools.build import build_documents, source_edition
from dndllm.fivetools.report import format_build
from tests.fivetools_fixtures import INDEX, SHARED, make_config, make_tree


@pytest.fixture
def cfg(tmp_path: Path):
    make_tree(tmp_path)
    return make_config(tmp_path)


def _docs(cfg) -> dict[str, dict]:
    rows = pq.read_table(cfg.out_dir / "documents.parquet").to_pylist()
    rows += pq.read_table(cfg.out_dir / "validation.parquet").to_pylist()
    return {r["id"]: r for r in rows}


# --- source mapping -------------------------------------------------------------------------


def test_unlisted_source_stops_the_build(tmp_path: Path) -> None:
    make_tree(tmp_path)
    cfg = make_config(
        tmp_path, sources=[{"id": "TB", "setting": "Multiverse", "book_kind": "supplement"}]
    )
    with pytest.raises(BuildError, match="CoS") as exc:
        build_documents(cfg)
    assert "XB" in str(exc.value) and "NEW" in str(exc.value)
    assert not cfg.out_dir.exists()


def test_listed_source_missing_from_5etools(tmp_path: Path) -> None:
    src = make_tree(tmp_path)
    (src / "adventure" / "adventure-new.json").unlink()
    cfg = make_config(tmp_path)
    with pytest.raises(BuildError, match="NEW"):
        build_documents(cfg)
    raw = make_config(tmp_path).sources + ()
    assert raw  # config itself is fine; only the data file is missing


def test_mapped_id_not_in_the_indexes(tmp_path: Path) -> None:
    make_tree(tmp_path)
    from dndllm.fivetools.config import parse_config
    from tests.fivetools_fixtures import make_raw

    raw = make_raw(tmp_path)
    raw["sources"].append({"id": "GHOST", "setting": "Multiverse", "book_kind": "supplement"})
    with pytest.raises(BuildError, match="GHOST"):
        build_documents(parse_config(raw))


def test_unreadable_index_hints_at_unlocking(tmp_path: Path) -> None:
    src = make_tree(tmp_path)
    (src / "books.json").write_bytes(b"\x00GITCRYPT\x00 encrypted")
    with pytest.raises(BuildError, match="git-crypt unlock"):
        build_documents(make_config(tmp_path))


def test_skipped_sources_are_reported(cfg) -> None:
    result = build_documents(cfg)
    assert result.skipped == [("XB", "Covered Book", "covered by the canonical entities")]
    assert not any(d["book"] == "XB" for d in result.docs)
    assert "covered by the canonical entities" in format_build(result, str(cfg.out_dir))


# --- sections -------------------------------------------------------------------------------


def test_header_example_and_subsections(cfg) -> None:
    docs = _docs_from(cfg)
    area = "CoS/Chapter 3: The Village of Barovia › Areas of the Village"
    head, body = docs[area]["text"].split("\n\n", 1)
    assert head == (
        "D&D 5e (Ravenloft) · Curse of Strahd · "
        "Chapter 3: The Village of Barovia › Areas of the Village"
    )
    assert body == "The goblins attack with 2d6 damage; DC 13"
    # Level 3 (subsection) entries start their own documents.
    assert docs[f"{area} › E1. Deeper One"]["text"].endswith("\n\nFirst room.")
    assert f"{area} › E2. Deeper Two" in docs


def _docs_from(cfg) -> dict[str, dict]:
    return {d["id"]: d for d in build_documents(cfg).docs}


def test_text_before_the_first_section_is_its_own_document(cfg) -> None:
    doc = _docs_from(cfg)["CoS/Chapter 3: The Village of Barovia"]
    assert doc["text"].endswith("\n\nBefore the first section.")


def test_multiverse_header_names_no_setting(cfg) -> None:
    doc = _docs_from(cfg)["TB/Chapter 1: Layouts › Boxes"]
    assert doc["text"].startswith("D&D 5e · Test Book · Chapter 1: Layouts › Boxes\n\n")


def test_config_title_overrides_the_5etools_name(cfg) -> None:
    assert all(
        d["book_title"] == "Brand New" for d in build_documents(cfg).docs if d["book"] == "NEW"
    )


def test_long_section_is_cut_at_its_titled_entries(cfg) -> None:
    docs = _docs_from(cfg)
    base = "TB/Chapter 2: Long › Big › Huge"
    assert docs[base]["text"].endswith("Short opening.")
    assert f"{base} › Part One" in docs and f"{base} › Part Two" in docs
    small = docs["TB/Chapter 2: Long › Big › Small"]
    assert "Kept Inside\nStays here." in small["text"]


def test_no_markup_left_and_unknown_markup_warns(cfg) -> None:
    result = build_documents(cfg)
    assert not any("{@" in d["text"] for d in result.docs)
    strange = next(d for d in result.docs if d["id"] == "TB/Chapter 1: Layouts › Strange")
    assert strange["checks_failed"] == ["entry:mysteryBox"]
    assert "Odd but readable." in strange["text"]
    assert result.warnings["entry:mysteryBox"] == 1


# --- metadata -------------------------------------------------------------------------------


def test_metadata(cfg) -> None:
    doc = _docs_from(cfg)["CoS/Chapter 3: The Village of Barovia › Areas of the Village"]
    assert doc["source"] == "dnd_5etools"
    assert doc["system"] == "D&D 5e"
    assert (doc["edition"], doc["source_edition"]) == ("both", "2014")
    assert (doc["setting"], doc["book_kind"], doc["book"]) == ("Ravenloft", "adventure", "CoS")
    assert doc["book_title"] == "Curse of Strahd"
    assert doc["name"] == "Chapter 3: The Village of Barovia › Areas of the Village"
    assert doc["page"] == 41
    assert doc["est_tokens"] > 0


@pytest.mark.parametrize(
    ("published", "edition"),
    [
        ("2024-05-21", "2014"),
        ("2024-07-16", "2014"),
        ("2024-09-17", "2024"),
        ("2025-11-11", "2024"),
    ],
)
def test_source_edition_follows_the_publication_date(published: str, edition: str) -> None:
    assert source_edition(published) == edition


def test_same_input_same_ids(cfg) -> None:
    assert [d["id"] for d in build_documents(cfg).docs] == [
        d["id"] for d in build_documents(cfg).docs
    ]


# --- duplicates, hold-outs, reproducibility -------------------------------------------------


def test_reprinted_section_is_stored_once(cfg) -> None:
    result = build_documents(cfg)
    with_shared = [d["id"] for d in result.docs if d["text"].endswith(SHARED)]
    assert with_shared == ["TB/Chapter 1: Layouts › Reprint"]
    assert result.sources["NEW"]["duplicates"] == 1


def test_holdouts(cfg) -> None:
    result = build_documents(cfg)
    docs = _docs(cfg)
    train = pq.read_table(cfg.out_dir / "documents.parquet").to_pylist()
    val = pq.read_table(cfg.out_dir / "validation.parquet").to_pylist()
    assert val and all(d["holdout"] == "val" for d in val)
    assert not any(d["holdout"] == "val" for d in train)
    assert any(d["holdout"] == "quiz" for d in train)
    assert not any(d["holdout"] == "quiz" and d["checks_failed"] for d in docs.values())
    assert len(docs) == len(result.docs)


def test_assignments_survive_rebuild_and_new_source(tmp_path: Path) -> None:
    make_tree(tmp_path)
    from dndllm.fivetools.config import parse_config
    from tests.fivetools_fixtures import make_raw

    raw = make_raw(tmp_path)
    without_cos = dict(
        raw,
        sources=[s if s["id"] != "CoS" else {"id": "CoS", "skip": "later"} for s in raw["sources"]],
    )
    build_documents(parse_config(without_cos))
    before = json.loads((tmp_path / "out" / "holdout.json").read_text())["assignments"]
    build_documents(parse_config(raw))
    after = json.loads((tmp_path / "out" / "holdout.json").read_text())["assignments"]
    assert {k: after[k] for k in before} == before
    assert len(after) > len(before)


def test_changed_seed_is_refused(tmp_path: Path) -> None:
    make_tree(tmp_path)
    build_documents(make_config(tmp_path))
    before = (tmp_path / "out" / "documents.parquet").read_bytes()
    with pytest.raises(BuildError, match="hold-out"):
        build_documents(make_config(tmp_path, seed=99))
    assert (tmp_path / "out" / "documents.parquet").read_bytes() == before


def _tree_hash(folder: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        h.update(str(p.relative_to(folder)).encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def test_rebuild_is_identical_and_source_untouched(cfg) -> None:
    source = _tree_hash(cfg.source_dir)
    build_documents(cfg)
    first = _tree_hash(cfg.out_dir)
    build_documents(cfg)
    assert _tree_hash(cfg.out_dir) == first
    assert _tree_hash(cfg.source_dir) == source


# --- report ---------------------------------------------------------------------------------


def test_report(cfg) -> None:
    text = format_build(build_documents(cfg), str(cfg.out_dir))
    assert "estimates" in text
    for part in (
        "Curse of Strahd",
        "Brand New",
        "Test Book",
        "adventure",
        "Ravenloft",
        "2024",
        "duplicates",
        "entry:mysteryBox",
        "val",
        "quiz",
        "XB",
    ):
        assert part in text, part


def test_index_fixture_is_consistent() -> None:
    ids = [e["id"] for e in INDEX["books.json"]["book"] + INDEX["adventures.json"]["adventure"]]
    assert ids == ["TB", "XB", "CoS", "NEW"]


def test_recipe_pointer_gets_the_full_recipe(cfg) -> None:
    docs = {d["id"]: d for d in build_documents(cfg).docs}
    text = docs["TB/Chapter 1: Layouts › Kitchen"]["text"]
    assert "A hearty snack.\nRecipe: Test Rolls\nMakes about 40 rolls." in text
    assert "- ½ cup cream" in text and "1. Preheat the oven." in text


@pytest.mark.parametrize("name", ["recipes.json", "homecrafts.json", "decks.json"])
def test_missing_reference_file_stops_the_build(cfg, name: str) -> None:
    (cfg.source_dir / name).unlink()
    with pytest.raises(BuildError, match=name):
        build_documents(cfg)

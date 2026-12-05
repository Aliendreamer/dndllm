import pytest

from dndllm.cosmere.build import mapped_books
from dndllm.cosmere.config import parse_config
from dndllm.documents import BuildError
from tests.cosmere_fixtures import config_dict, write_source


@pytest.fixture
def setup(tmp_path):
    source = write_source(tmp_path / "src")
    return source, parse_config(config_dict(source, tmp_path / "out"))


def test_mapped_books_in_config_order(setup):
    _, cfg = setup
    assert [b.key for b in mapped_books(cfg)] == ["alpha", "beta"]


def test_unlisted_pdf_stops_the_build_and_writes_nothing(setup, tmp_path):
    source, cfg = setup
    (source / "general" / "stray.pdf").write_bytes((source / "alpha.pdf").read_bytes())
    with pytest.raises(BuildError, match="general/stray.pdf"):
        mapped_books(cfg)
    assert not (tmp_path / "out").exists()


def test_listed_pdf_missing_from_the_folder_is_an_error(setup):
    source, cfg = setup
    (source / "general" / "beta.pdf").unlink()
    with pytest.raises(BuildError, match="not in"):
        mapped_books(cfg)


def test_missing_source_folder_is_an_error(tmp_path):
    cfg = parse_config(config_dict(tmp_path / "nowhere", tmp_path / "out"))
    with pytest.raises(BuildError, match="source folder not found"):
        mapped_books(cfg)


def test_extraction_is_cached_per_book(setup, monkeypatch):
    import dndllm.cosmere.build as build

    _, cfg = setup
    book = mapped_books(cfg)[0]
    first = build.extract_cached(cfg, book)
    assert (cfg.out_dir / "extract" / "alpha.json").exists()

    def no_pdf_reading(path):
        raise AssertionError("the PDF was read again")

    monkeypatch.setattr(build, "read_pages", no_pdf_reading)
    assert build.extract_cached(cfg, book) == first


def test_changed_pdf_is_read_again(setup):
    import dndllm.cosmere.build as build

    source, cfg = setup
    book = mapped_books(cfg)[1]
    build.extract_cached(cfg, book)
    (source / "general" / "beta.pdf").write_bytes((source / "alpha.pdf").read_bytes())
    assert build.extract_cached(cfg, book).pages == 6


def test_changed_extraction_rules_read_again(setup):
    import dataclasses

    import dndllm.cosmere.build as build

    _, cfg = setup
    book = mapped_books(cfg)[0]
    build.extract_cached(cfg, book)
    stamped = dataclasses.replace(cfg, watermark_fonts=("Helvetica-Bold",))
    lines = build.extract_cached(stamped, book).lines
    assert "Highstorm Warnings" not in [line.plain() for line in lines]


@pytest.mark.parametrize("damage", ["{", "[]", "null", "broken-slot"])
def test_damaged_cache_is_rebuilt(setup, damage):
    import json

    import dndllm.cosmere.build as build

    _, cfg = setup
    book = mapped_books(cfg)[0]
    first = build.extract_cached(cfg, book)
    path = cfg.out_dir / "extract" / "alpha.json"
    if damage == "broken-slot":
        saved = json.loads(path.read_text())
        saved["extract"]["lines"][0]["parts"] = [{"sig": [], "token": None}]
        damage = json.dumps(saved)
    path.write_text(damage)
    assert build.extract_cached(cfg, book) == first


def test_new_extractor_version_reads_again(setup, monkeypatch):
    import dndllm.cosmere.build as build

    _, cfg = setup
    book = mapped_books(cfg)[0]
    build.extract_cached(cfg, book)
    calls = []
    real = build.read_pages
    monkeypatch.setattr(build, "read_pages", lambda path: calls.append(path) or real(path))
    monkeypatch.setattr(build, "EXTRACTOR_VERSION", build.EXTRACTOR_VERSION + 1)
    build.extract_cached(cfg, book)
    assert len(calls) == 1


# ---- 5.1 documents, the learned catalog ------------------------------------------------------

from dndllm.cosmere.build import build_documents, document_id, header, learn_catalog  # noqa: E402
from dndllm.cosmere.extract import BookExtract, Line, Slot  # noqa: E402

A, B = ((4,), 0.9), ((15,), 1.3)


def _book(*slots):
    line = Line(1, 0, 10, 0, 10, "Helvetica", 9.5, parts=list(slots))
    return BookExtract(pages=1, lines=[line], stats={})


def test_catalog_needs_three_votes_and_ninety_percent():
    agree = _book(*[Slot(A, "1 action")] * 3)
    split = _book(*[Slot(B, "reaction")] * 9, Slot(B, "free action"), Slot(B, "free action"))
    assert learn_catalog([agree, split]) == {A: "1 action"}
    assert learn_catalog([_book(Slot(A, "1 action"), Slot(A, "1 action"))]) == {}


def test_header_names_setting_book_and_path():
    path = ("Character Creation", "Step 3: Attributes")
    assert header("Stormlight", "Stormlight Handbook", path) == (
        "Cosmere (Stormlight) · Stormlight Handbook · Character Creation › Step 3: Attributes"
    )
    assert header("none", "GM Rules Overview", ("Rules",)) == "Cosmere · GM Rules Overview · Rules"


def test_ids_are_slugs_of_the_path_numbered_on_repeat():
    used: set[str] = set()
    first = document_id("alpha", ("Chapter One: Storms", "Gathering Light"), used)
    again = document_id("alpha", ("Chapter One: Storms", "Gathering Light"), used)
    assert (first, again) == (
        "alpha.chapter-one-storms.gathering-light",
        "alpha.chapter-one-storms.gathering-light-2",
    )


# ---- 5.2 a whole build of the fixture folder -------------------------------------------------


def _hashes(folder):
    import hashlib

    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_fixture_build_writes_documents(setup):
    import pyarrow.parquet as pq

    source, cfg = setup
    before = _hashes(source)
    result = build_documents(cfg)
    assert _hashes(source) == before  # the source folder is only read
    names = [d["name"] for d in result.docs]
    assert names == [
        "Chapter One: Storms › Gathering Light",
        "Chapter One: Storms › Gathering Light › Stonestance",
        "Chapter One: Storms › Chasm Hound",
        "Chapter One: Storms › Ridge Scout",
        "Chapter One: Storms › Storm Warden",
        "Chapter One: Storms › Cave Lurker",
        "Rules Overview",
    ]
    light = result.docs[0]
    assert light["text"].startswith(
        "Cosmere (Stormlight) · Alpha Handbook · Chapter One: Storms › Gathering Light\n\n"
        "The highstorm rolls across the broken plains, and every scout on the plateau"
    )
    stance = result.docs[1]
    assert "Highstorm Warnings\nWardens ring the bells" in stance["text"]
    assert "in-box" in stance["checks_failed"] and "in-box" not in light["checks_failed"]
    assert light["system"] == "Cosmere" and light["type"] == "Section" and light["book"] == "alpha"
    assert result.docs[-1]["text"].startswith("Cosmere · Beta Overview · Rules Overview\n\n")
    hound = result.docs[2]["text"]
    assert "Health: 13 (3-23)\nDeflect: 1\nPhysical Skills: Athletics +4" in hound
    train = pq.read_table(cfg.out_dir / "documents.parquet").to_pydict()
    val = pq.read_table(cfg.out_dir / "validation.parquet").to_pydict()
    assert len(train["id"]) + len(val["id"]) == 7 and not set(train["id"]) & set(val["id"])
    assert result.books["alpha"]["skipped sections"] == 1


def test_fixture_rebuild_is_byte_identical(setup):
    _, cfg = setup
    build_documents(cfg)
    outputs = {f: (cfg.out_dir / f).read_bytes() for f in ("documents.parquet", "holdout.json")}
    build_documents(cfg)
    assert outputs == {f: (cfg.out_dir / f).read_bytes() for f in outputs}


def test_unknown_icons_are_warned_without_a_catalog(setup):
    _, cfg = setup
    result = build_documents(cfg)
    light = result.docs[0]
    assert "unknown-icon" in light["checks_failed"]
    assert "Use to Disengage from the fight." in light["text"]
    assert result.books["alpha"]["unknown icons"] == 2  # one in a sentence, one in a heading
    assert "unknown-icon" in result.docs[1]["checks_failed"]


def test_learned_tokens_appear_in_text_and_titles(setup, monkeypatch):
    import dndllm.cosmere.build as build

    _, cfg = setup
    monkeypatch.setattr(build, "learn_catalog", lambda books: {((4,), 0.9): "1 action"})
    result = build.build_documents(cfg)
    light, stance = result.docs[0], result.docs[1]
    assert "Use [1 action] to Disengage from the fight." in light["text"]
    assert stance["name"].endswith("› [1 action] Stonestance")
    assert result.books["alpha"]["icons by shape"] == 2
    assert "unknown-icon" not in light["checks_failed"] + stance["checks_failed"]


def test_duplicate_bodies_are_stored_once(setup, tmp_path):
    import dataclasses

    source, cfg = setup
    (source / "copy.pdf").write_bytes((source / "general" / "beta.pdf").read_bytes())
    extra = dataclasses.replace(cfg.books[1], file="copy.pdf", key="copy")
    cfg = dataclasses.replace(cfg, books=(*cfg.books, extra))
    result = build_documents(cfg)
    assert [d["book"] for d in result.docs].count("copy") == 0
    assert result.books["copy"]["duplicates"] == 1

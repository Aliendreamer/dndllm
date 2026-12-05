import json

import pyarrow.parquet as pq
import pytest

from dndllm.documents import (
    DOCUMENTS,
    HOLDOUT,
    QUIZ,
    VAL,
    VALIDATION,
    BuildError,
    HoldoutSettings,
    assign,
    write_documents,
)

SETTINGS = HoldoutSettings(seed=7, val_fraction=0.1, quiz_fraction=0.1)


def _doc(i: int, book: str = "b1", chapter: str = "One", type_: str = "Section") -> dict:
    text = f"Header\n\nBody of section {i}."
    return {
        "id": f"{book}.s{i:03d}",
        "source": "test",
        "text": text,
        "est_tokens": 5,
        "sha1": f"{i:040x}",
        "system": "Test",
        "edition": "",
        "source_edition": "",
        "setting": "",
        "book_kind": "core",
        "book": book,
        "book_title": book.upper(),
        "type": type_,
        "name": f"{chapter} › Section {i}",
        "page": i,
        "checks_failed": [],
        "chapter": chapter,  # not a column: used as the stratum, never written
    }


def _docs() -> list[dict]:
    return [_doc(i, chapter="One" if i < 50 else "Two") for i in range(100)]


def test_stratum_spreads_the_sets_over_its_groups():
    docs = _docs()
    assignments, _ = assign(docs, {}, 7, 0.1, 0.1, stratum=lambda d: d["chapter"])
    val_chapters = sorted(d["chapter"] for d in docs if assignments[d["id"]] == VAL)
    assert val_chapters == ["One"] * 5 + ["Two"] * 5


def test_default_stratum_is_the_type():
    docs = [_doc(i, type_="Spell" if i < 80 else "Lore") for i in range(100)]
    assignments, _ = assign(docs, {}, 7, 0.1, 0.1)
    val_types = sorted(d["type"] for d in docs if assignments[d["id"]] == VAL)
    assert val_types == ["Lore"] * 2 + ["Spell"] * 8


def test_write_documents_writes_three_files(tmp_path):
    missing = write_documents(tmp_path, _docs(), SETTINGS, stratum=lambda d: d["chapter"])
    assert missing == []
    train = pq.read_table(tmp_path / DOCUMENTS).to_pydict()
    val = pq.read_table(tmp_path / VALIDATION).to_pydict()
    assert len(train["id"]) == 90 and len(val["id"]) == 10
    assert not set(train["id"]) & set(val["id"])
    assert "chapter" not in train
    assert train["holdout"].count(QUIZ) == 10
    saved = json.loads((tmp_path / HOLDOUT).read_text())
    assert saved["seed"] == 7 and len(saved["assignments"]) == 100


def test_rewrite_is_byte_identical(tmp_path):
    write_documents(tmp_path, _docs(), SETTINGS)
    first = {f: (tmp_path / f).read_bytes() for f in (DOCUMENTS, VALIDATION, HOLDOUT)}
    write_documents(tmp_path, _docs(), SETTINGS)
    assert first == {f: (tmp_path / f).read_bytes() for f in first}


def test_changed_seed_is_refused_and_nothing_written(tmp_path):
    write_documents(tmp_path, _docs(), SETTINGS)
    before = (tmp_path / DOCUMENTS).read_bytes()
    with pytest.raises(BuildError, match="hold-out sets never change"):
        write_documents(tmp_path, _docs()[:50], HoldoutSettings(8, 0.1, 0.1))
    assert (tmp_path / DOCUMENTS).read_bytes() == before


def test_damaged_holdout_file_is_reported(tmp_path):
    (tmp_path / HOLDOUT).write_text("{not json")
    with pytest.raises(BuildError, match="damaged"):
        write_documents(tmp_path, _docs(), SETTINGS)


def test_missing_ids_are_reported_and_keep_their_set(tmp_path):
    write_documents(tmp_path, _docs(), SETTINGS)
    gone = _docs()[0]["id"]
    missing = write_documents(tmp_path, _docs()[1:], SETTINGS)
    assert missing == [gone]
    assert gone in json.loads((tmp_path / HOLDOUT).read_text())["assignments"]

import json

from tests.dnd_fixtures import make_canonical_folder


def test_fixture_folder_has_books_side_files_and_an_empty_book(tmp_path):
    root = make_canonical_folder(tmp_path / "canonical")
    books = sorted(p.name for p in root.glob("*.json") if p.name.count(".") == 1)
    assert books == ["core14.json", "core24.json", "setting14.json", "slice.json", "srd.json"]
    for name in books:
        data = json.loads((root / name).read_text())
        assert {"book", "entities"} <= set(data)
    assert (root / "core24.report.json").exists() and (root / "core14.json.bak").exists()
    assert json.loads((root / "slice.json").read_text())["entities"] == []

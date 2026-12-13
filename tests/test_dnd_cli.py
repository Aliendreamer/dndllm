import json

import pytest
import yaml

from dndllm.cli import main
from tests.cli_helpers import assert_clean_fail
from tests.dnd_fixtures import add_facts_book, config_dict, make_canonical_folder


@pytest.fixture
def config_file(tmp_path):
    root = make_canonical_folder(tmp_path / "canonical")
    path = tmp_path / "dnd.yaml"
    path.write_text(yaml.safe_dump(config_dict(root, tmp_path / "out")))
    return path


def test_help_lists_dnd_build(capsys):
    with pytest.raises(SystemExit):
        main(["dnd", "--help"])
    assert "build" in capsys.readouterr().out


def test_build_prints_the_report(config_file, tmp_path, capsys):
    assert main(["dnd", "build", "--config", str(config_file)]) == 0
    out = capsys.readouterr().out
    assert "estimates" in out
    for word in (
        "Player's Handbook (2024)",
        "Glass Coast Guide (2014)",
        "2014",
        "2024",
        "both",
        "Multiverse",
        "Glass Coast",
        "Spell",
        "Monster",
        "declined 1",
        "empty 1",
        "duplicate 1",
        "srd.json",
        "slice.json",
        "train",
        "quiz",
        "val",
    ):
        assert word in out, word
    assert (tmp_path / "out" / "documents.parquet").exists()


def test_bad_config_fails_cleanly(tmp_path, capsys):
    bad = tmp_path / "dnd.yaml"
    bad.write_text(yaml.safe_dump({"books": [{"file": "x.json", "book_kind": "adventure"}]}))
    assert main(["dnd", "build", "--config", str(bad)]) == 1
    assert_clean_fail(capsys, "book_kind")


def test_missing_config_fails_cleanly(tmp_path, capsys):
    assert main(["dnd", "build", "--config", str(tmp_path / "nope.yaml")]) == 1
    assert_clean_fail(capsys, "nope.yaml")


def test_unmapped_book_fails_cleanly(config_file, tmp_path, capsys):
    (tmp_path / "canonical" / "newbook.json").write_text(json.dumps({"entities": []}))
    assert main(["dnd", "build", "--config", str(config_file)]) == 1
    assert_clean_fail(capsys, "newbook.json")


def test_missing_source_folder_fails_cleanly(tmp_path, capsys):
    path = tmp_path / "dnd.yaml"
    path.write_text(yaml.safe_dump(config_dict(tmp_path / "nowhere", tmp_path / "out")))
    assert main(["dnd", "build", "--config", str(path)]) == 1
    assert_clean_fail(capsys, "nowhere")


def test_build_report_shows_facts_tables_and_unrendered(config_file, tmp_path, capsys):
    canonical = tmp_path / "canonical"
    add_facts_book(canonical)
    data = json.loads((canonical / "core24.json").read_text())
    data["entities"][-3]["fields"]["hd"] = "eight"
    (canonical / "core24.json").write_text(json.dumps(data))
    assert main(["dnd", "build", "--config", str(config_file)]) == 0
    out = capsys.readouterr().out
    assert "facts blocks: Class 1, Weapon 1" in out
    assert "book tables: owned 1, standalone 1" in out
    assert "not rendered: field:hd 1" in out

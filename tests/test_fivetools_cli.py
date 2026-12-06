"""CLI: `dndllm 5etools build`."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from dndllm.cli import main
from tests.fivetools_fixtures import make_raw, make_tree


@pytest.fixture
def config_file(tmp_path: Path) -> Path:
    make_tree(tmp_path)
    path = tmp_path / "5etools.yaml"
    path.write_text(yaml.safe_dump(make_raw(tmp_path)))
    return path


def _assert_clean_fail(capsys, *words) -> None:
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert "FAIL" in text and "Traceback" not in text
    for word in words:
        assert word in text


def test_help_lists_5etools_build(capsys) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    assert "5etools" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        main(["5etools", "--help"])
    assert "build" in capsys.readouterr().out


def test_build_prints_the_report(config_file: Path, tmp_path: Path, capsys) -> None:
    assert main(["5etools", "build", "--config", str(config_file)]) == 0
    out = capsys.readouterr().out
    assert "dndllm 5etools build" in out and "estimates" in out and "Curse of Strahd" in out
    assert (tmp_path / "out" / "documents.parquet").exists()


def test_bad_config_fails_cleanly(tmp_path: Path, capsys) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("max_tokens: 0\n")
    assert main(["5etools", "build", "--config", str(bad)]) == 1
    _assert_clean_fail(capsys)


def test_unlisted_source_fails_cleanly(config_file: Path, capsys) -> None:
    raw = yaml.safe_load(config_file.read_text())
    raw["sources"] = [s for s in raw["sources"] if s["id"] != "CoS"]
    config_file.write_text(yaml.safe_dump(raw))
    assert main(["5etools", "build", "--config", str(config_file)]) == 1
    _assert_clean_fail(capsys, "CoS")

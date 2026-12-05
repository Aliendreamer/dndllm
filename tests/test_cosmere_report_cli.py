import pytest

from dndllm.cli import main
from dndllm.cosmere.build import build_documents
from dndllm.cosmere.config import parse_config
from dndllm.cosmere.report import format_build
from tests.cosmere_fixtures import config_dict, write_config, write_source


@pytest.fixture
def config_file(tmp_path):
    source = write_source(tmp_path / "src")
    return write_config(tmp_path / "cosmere.yaml", source, tmp_path / "out")


def test_report_counts_every_book(tmp_path):
    source = write_source(tmp_path / "src")
    result = build_documents(parse_config(config_dict(source, tmp_path / "out")))
    report = format_build(result, "out")
    assert "estimates" in report
    alpha = next(line for line in report.splitlines() if line.lstrip().startswith("Alpha Handbook"))
    assert " 6 pages" in alpha and " 6 docs" in alpha
    for word in (
        "Beta Overview",
        "skipped sections 1",
        "furniture lines 12",
        "unknown icons 2",
        "shortest",
        "median",
        "learned icon catalog: none",
        "train",
        "quiz",
        "val",
    ):
        assert word in report, word


def test_help_lists_cosmere_build(capsys):
    with pytest.raises(SystemExit):
        main(["cosmere", "--help"])
    assert "build" in capsys.readouterr().out


def test_cli_build_prints_the_report(config_file, capsys):
    assert main(["cosmere", "build", "--config", str(config_file)]) == 0
    assert "Alpha Handbook" in capsys.readouterr().out


def _assert_clean_fail(capsys, *words):
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert "FAIL" in text and "Traceback" not in text
    for word in words:
        assert word in text


def test_cli_bad_config_fails_cleanly(tmp_path, capsys):
    bad = tmp_path / "bad.yaml"
    bad.write_text("seed: [1\n")
    assert main(["cosmere", "build", "--config", str(bad)]) != 0
    _assert_clean_fail(capsys, "YAML")


def test_cli_unmapped_pdf_fails_cleanly(config_file, tmp_path, capsys):
    (tmp_path / "src" / "extra.pdf").write_bytes((tmp_path / "src" / "alpha.pdf").read_bytes())
    assert main(["cosmere", "build", "--config", str(config_file)]) != 0
    _assert_clean_fail(capsys, "extra.pdf", "no documents were written")
    assert not (tmp_path / "out" / "documents.parquet").exists()

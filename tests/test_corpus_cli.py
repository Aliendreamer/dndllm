import json

import pytest
import yaml

import dndllm.corpus.fetch as fetch
from dndllm.cli import main
from tests.corpus_fixtures import FixtureFetcher, fixture_config_dict, make_fixture_repo


def _config_file(tmp_path, out_dir):
    path = tmp_path / "corpus.yaml"
    path.write_text(yaml.safe_dump(fixture_config_dict(out_dir)))
    return path


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """A fixture config file, with the real Hub fetcher swapped for the offline fixture one."""
    layout = make_fixture_repo(tmp_path / "hub")
    fixture = FixtureFetcher(tmp_path / "hub", layout)
    monkeypatch.setattr(fetch, "HubFetcher", lambda raw_dir: fixture)
    return _config_file(tmp_path, tmp_path / "out")


def test_help_lists_corpus_commands(capsys):
    with pytest.raises(SystemExit):
        main(["corpus", "--help"])
    out = capsys.readouterr().out
    assert "build" in out and "status" in out


def test_status_before_build_reports_zero(setup, capsys):
    assert main(["corpus", "status", "--config", str(setup)]) == 0
    out = capsys.readouterr().out
    assert "estimate" in out
    assert "fineweb_edu" in out and "0%" in out
    assert "pending" in out


def test_build_then_status(setup, capsys):
    assert main(["corpus", "build", "--config", str(setup)]) == 0
    build_out = capsys.readouterr().out
    assert "train-00000.parquet" in build_out  # progress line per shard
    assert main(["corpus", "status", "--config", str(setup)]) == 0
    out = capsys.readouterr().out
    assert "100%" in out
    assert "duplicate" not in out or "dropped" in out
    assert "pending: none" in out


def test_build_one_source(setup, capsys):
    assert main(["corpus", "build", "--config", str(setup), "--source", "gutenberg"]) == 0
    capsys.readouterr()
    main(["corpus", "status", "--config", str(setup), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["sources"]["gutenberg"]["pending"] is False
    assert data["sources"]["fineweb_edu"]["pending"] is True


def test_status_json_is_one_object(setup, capsys):
    main(["corpus", "build", "--config", str(setup)])
    capsys.readouterr()
    assert main(["corpus", "status", "--config", str(setup), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["pending"] is False
    assert data["estimate_rule"] == "characters / 4"
    assert set(data["sources"]) == {"fineweb_edu", "cosmopedia", "gutenberg"}
    assert data["sources"]["fineweb_edu"]["drops"]


def _assert_clean_fail(capsys, *words):
    captured = capsys.readouterr()
    text = captured.out + captured.err
    assert "FAIL" in text and "Traceback" not in text
    for word in words:
        assert word in text


def test_bad_config_fails_cleanly(tmp_path, capsys):
    bad = tmp_path / "corpus.yaml"
    bad.write_text("target_tokens: -1\n")
    assert main(["corpus", "build", "--config", str(bad)]) == 1
    _assert_clean_fail(capsys, "sources is required")


def test_missing_config_fails_cleanly(tmp_path, capsys):
    assert main(["corpus", "status", "--config", str(tmp_path / "nope.yaml")]) == 1
    _assert_clean_fail(capsys, "nope.yaml")


def test_network_failure_fails_cleanly(setup, monkeypatch, capsys):
    class Down(FixtureFetcher):
        def __init__(self):
            pass

        def list_files(self, source, stream):
            raise ConnectionError("Hugging Face unreachable\nlots of detail")

    monkeypatch.setattr(fetch, "HubFetcher", lambda raw_dir: Down())
    assert main(["corpus", "build", "--config", str(setup)]) == 1
    _assert_clean_fail(capsys, "Hugging Face unreachable", "re-run")


def test_build_refusal_fails_cleanly(setup, capsys):
    main(["corpus", "build", "--config", str(setup)])
    data = yaml.safe_load(setup.read_text())
    data["target_tokens"] = 5_000
    setup.write_text(yaml.safe_dump(data))
    assert main(["corpus", "build", "--config", str(setup)]) == 1
    _assert_clean_fail(capsys, "never truncated")


def test_corrupt_state_fails_cleanly(setup, tmp_path, capsys):
    main(["corpus", "build", "--config", str(setup)])
    (tmp_path / "out" / "gutenberg" / "state.json").write_text("{ half written")
    assert main(["corpus", "status", "--config", str(setup)]) == 1
    _assert_clean_fail(capsys, "state.json")


def test_unexpected_config_shape_fails_cleanly(tmp_path, capsys):
    bad = tmp_path / "corpus.yaml"
    bad.write_text("- just\n- a list\n")
    assert main(["corpus", "status", "--config", str(bad)]) == 1
    _assert_clean_fail(capsys, "mapping")

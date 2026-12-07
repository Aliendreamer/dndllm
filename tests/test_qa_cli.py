import pytest

from dndllm.cli import main
from tests.qa_fixtures import write_setup
from tests.test_qa_build import FakeClient


@pytest.fixture
def fake_model(monkeypatch):
    import dndllm.qa.client as client

    monkeypatch.setattr(client, "OllamaClient", lambda *a, **kw: FakeClient())


def test_help_lists_the_qa_commands(capsys):
    with pytest.raises(SystemExit):
        main(["qa", "--help"])
    out = capsys.readouterr().out
    assert "build" in out and "pilot" in out


def test_build_prints_the_report(tmp_path, fake_model, capsys):
    config = write_setup(tmp_path)
    assert main(["qa", "build", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "dndllm qa build" in out and "pairs" in out
    assert (tmp_path / "qa" / "pairs.parquet").exists()


def test_pilot_prints_its_summary(tmp_path, fake_model, capsys):
    config = write_setup(tmp_path)
    assert main(["qa", "pilot", "--config", str(config), "--sample", "2"]) == 0
    out = capsys.readouterr().out
    assert "pilot: 2 documents" in out and "estimated full run" in out
    assert (tmp_path / "qa" / "pilot.txt").exists()


def test_pilot_help_lists_source(capsys):
    with pytest.raises(SystemExit):
        main(["qa", "pilot", "--help"])
    out = capsys.readouterr().out
    assert "--source" in out and "dnd_5etools" in out


def test_pilot_of_one_input(tmp_path, fake_model, capsys):
    config = write_setup(tmp_path)
    assert main(["qa", "pilot", "--config", str(config), "--source", "dnd_5etools"]) == 0
    assert "pilot: 3 documents" in capsys.readouterr().out  # all three 5etools ones


def test_pilot_of_an_unknown_input_fails_cleanly(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        main(["qa", "pilot", "--config", str(write_setup(tmp_path)), "--source", "nowhere"])
    assert exc.value.code == 2 and "invalid choice" in capsys.readouterr().err


def test_config_error_is_one_line(tmp_path, capsys):
    config = write_setup(tmp_path, max_pairs=0)
    assert main(["qa", "build", "--config", str(config)]) == 1
    out = capsys.readouterr().out
    assert out.startswith("FAIL") and "max_pairs" in out and "Traceback" not in out


def test_unreachable_model_is_one_line_and_keeps_stored_replies(tmp_path, capsys, monkeypatch):
    import dndllm.qa.client as client

    monkeypatch.setattr(client, "RETRY_WAITS", (0, 0))
    config = write_setup(tmp_path, ollama_url="http://127.0.0.1:9")
    assert main(["qa", "pilot", "--config", str(config)]) == 1
    out = capsys.readouterr().out
    assert out.startswith("FAIL") and "127.0.0.1:9" in out and "stored replies are kept" in out


def test_missing_documents_name_the_build_to_run(tmp_path, fake_model, capsys):
    config = write_setup(tmp_path)
    (tmp_path / "dnd" / "documents.parquet").unlink()
    assert main(["qa", "build", "--config", str(config)]) == 1
    assert "dndllm dnd build" in capsys.readouterr().out

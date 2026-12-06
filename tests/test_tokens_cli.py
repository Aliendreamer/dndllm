"""CLI: `dndllm tokenizer train|report` and `dndllm tokens build|status`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from dndllm.cli import main
from tests.tokenizer_fixtures import make_data_tree, make_raw


@pytest.fixture
def config(tmp_path: Path) -> Path:
    path = tmp_path / "tokenizer.yaml"
    path.write_text(yaml.safe_dump(make_raw(make_data_tree(tmp_path))))
    return path


def test_help_lists_commands(capsys) -> None:
    with pytest.raises(SystemExit):
        main(["--help"])
    out = capsys.readouterr().out
    assert "tokenizer" in out and "tokens" in out
    with pytest.raises(SystemExit):
        main(["tokenizer", "--help"])
    out = capsys.readouterr().out
    assert "train" in out and "report" in out
    with pytest.raises(SystemExit):
        main(["tokens", "--help"])
    out = capsys.readouterr().out
    assert "build" in out and "status" in out


def test_bad_config_fails_cleanly(tmp_path: Path, capsys) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("vocab_size: 99999999\n")
    assert main(["tokenizer", "train", "--config", str(bad)]) == 1
    out = capsys.readouterr().out
    assert out.startswith("FAIL") and "Traceback" not in out


def test_tokens_before_tokenizer_fails_cleanly(config: Path, capsys) -> None:
    assert main(["tokens", "build", "--config", str(config)]) == 1
    out = capsys.readouterr().out
    assert "\nFAIL" in out and "dndllm tokenizer train" in out and "nothing was written" in out


def test_missing_input_fails_cleanly(config: Path, capsys) -> None:
    raw = yaml.safe_load(config.read_text())
    (Path(raw["domain_dirs"]["dnd"]) / "documents.parquet").unlink()
    assert main(["tokenizer", "train", "--config", str(config)]) == 1
    out = capsys.readouterr().out
    assert "\nFAIL" in out and "dndllm dnd build" in out


def test_status_before_tokenizing(config: Path, capsys) -> None:
    assert main(["tokens", "status", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "fineweb_edu" in out and "pending" in out


def test_train_build_status(config: Path, capsys) -> None:
    assert main(["tokenizer", "train", "--config", str(config)]) == 0
    assert "fingerprint" in capsys.readouterr().out
    assert main(["tokens", "build", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "dnd/train-00000" in out  # progress line per file
    assert main(["tokens", "status", "--config", str(config)]) == 0
    out = capsys.readouterr().out
    assert "pending: none" in out and "dnd" in out
    assert main(["tokens", "status", "--config", str(config), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    dnd = next(r for r in data["rows"] if r["source"] == "dnd" and r["split"] == "train")
    assert dnd["docs"] == 30 and data["pending"] == 0


def test_retrain_in_use_needs_force(config: Path, capsys) -> None:
    main(["tokenizer", "train", "--config", str(config)])
    main(["tokens", "build", "--config", str(config)])
    capsys.readouterr()
    assert main(["tokenizer", "train", "--config", str(config)]) == 1
    assert "--force" in capsys.readouterr().out
    assert main(["tokenizer", "train", "--config", str(config), "--force"]) == 0


def test_report(config: Path, capsys) -> None:
    assert main(["tokenizer", "report", "--config", str(config), "--weights", "0,0.1"]) == 0
    out = capsys.readouterr().out
    assert "tokens/word" in out and "Roshar" in out
    assert (
        main(["tokenizer", "report", "--config", str(config), "--json", "--sample-chars", "5000"])
        == 0
    )
    data = json.loads(capsys.readouterr().out)
    assert data["sample_chars"] == 5000


@pytest.mark.parametrize("weights", ["0,0.6", "-0.1", "nan"])
def test_report_rejects_out_of_range_weights(config: Path, weights: str, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["tokenizer", "report", "--config", str(config), "--weights", weights])
    assert exc.value.code == 2
    assert "from 0 to 0.5" in capsys.readouterr().err


def test_build_rejects_unknown_source(config: Path, capsys) -> None:
    assert main(["tokens", "build", "--config", str(config), "--source", "cosmeer"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("FAIL") and "cosmeer" in out and "known:" in out


def test_retokenize_resume_hint_drops_the_flag(capsys) -> None:
    with pytest.raises(SystemExit):
        main(["tokens", "build", "--help"])
    assert "without this flag" in capsys.readouterr().out

import subprocess
import sys

import pytest

from dndllm.cli import main


def test_help_lists_subcommands(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "gpu-check" in out
    assert "trial-run" in out


def test_no_subcommand_prints_help_and_fails(capsys):
    assert main([]) != 0
    assert "gpu-check" in capsys.readouterr().out


def test_python_dash_m_runs_the_cli():
    result = subprocess.run(
        [sys.executable, "-m", "dndllm", "--help"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0
    assert "trial-run" in result.stdout

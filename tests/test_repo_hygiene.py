"""Copyrighted books and generated outputs must never be committable; bundled data must be."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(), reason="needs a git checkout"
)


def _ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "-q", path], cwd=ROOT, capture_output=True, check=False
    )
    return result.returncode == 0


@pytest.mark.parametrize(
    "path",
    ["runs/trial-run.json", "data/shard_000.bin", "checkpoints/step_1000.pt", "D&D/book.pdf",
     "Cosmere/book.pdf", "model.safetensors"],
)
def test_outputs_and_books_are_ignored(path):
    assert _ignored(path)


def test_bundled_trial_run_text_is_not_ignored():
    assert not _ignored("dndllm/trial_run/data/tiny.txt")

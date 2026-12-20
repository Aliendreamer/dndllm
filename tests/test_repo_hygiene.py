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


ENCRYPTED_DIRS = ("sources/", "data/")


def _encrypted(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-attr", "filter", "--", path], cwd=ROOT, capture_output=True, text=True
    )
    return result.stdout.strip().endswith(": filter: git-crypt")


@pytest.mark.parametrize(
    "path",
    [
        "data/corpus/fineweb_edu/train-00000.parquet",
        "data/tokens/dnd/train-00000.bin",
        "data/cosmere/extract/stormlight-handbook.json",
    ],
)
def test_large_and_rebuildable_data_is_ignored(path):
    assert _ignored(path)


@pytest.mark.parametrize(
    "path",
    [
        "data/dnd/documents.parquet",
        "data/dnd/holdout.json",
        "data/dnd_5etools/documents.parquet",
        "data/cosmere/documents.parquet",
        "data/qa/pairs.parquet",
        "data/toolchat/raw/2026-12-15.jsonl",
        "data/toolchat/reports/batch-001.json",
        "data/toolchat/conversations.parquet",
        "data/toolchat/rules.yaml",
        "data/toolchat/rules-2.yaml",
        "data/toolchat/look-alikes.yaml",
        "data/tokenizer/tokenizer.json",
        "sources/5etools/book/book-vgm.json",
    ],
)
def test_committed_data_is_tracked_only_encrypted(path):
    assert not _ignored(path)
    assert _encrypted(path)


def test_every_tracked_data_file_is_encrypted():
    tracked = subprocess.run(
        ["git", "ls-files", "--", *ENCRYPTED_DIRS], cwd=ROOT, capture_output=True, text=True
    ).stdout.split()
    assert [p for p in tracked if not _encrypted(p)] == []

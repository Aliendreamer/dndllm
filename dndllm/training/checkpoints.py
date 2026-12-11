"""Checkpoint files: `<run>/checkpoints/step-<n>.pt` (design D2, D5)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import torch

from dndllm.io import write_atomic
from dndllm.training.config import TrainingError

KEEP = 2  # the newest this many stay, plus the milestones


def _all(run_dir: Path) -> list[Path]:
    return sorted((run_dir / "checkpoints").glob("step-*.pt"))


def _step(path: Path) -> int:
    return int(path.stem.removeprefix("step-"))


def latest(run_dir: Path) -> Path | None:
    return next(reversed(_all(run_dir)), None)


def _drop_left_overs(folder: Path) -> None:
    """Remove files whose writing was cut off: each can be 1.5 GB."""
    for left_over in folder.glob("*.tmp"):
        left_over.unlink()


def save(run_dir: Path, step: int, state: dict, milestone_steps: int) -> Path:
    """Write a checkpoint, then delete the older ones that are not milestones."""
    folder = run_dir / "checkpoints"
    folder.mkdir(parents=True, exist_ok=True)
    _drop_left_overs(folder)
    path = folder / f"step-{step:09}.pt"
    try:
        write_atomic(path, lambda tmp: torch.save(state, tmp))
    except RuntimeError as exc:  # how PyTorch reports a full disk
        _drop_left_overs(folder)
        raise TrainingError(f"cannot write {path}: {exc}") from exc
    for old in _all(run_dir)[:-KEEP]:
        if _step(old) % milestone_steps:
            old.unlink()
    return path


def load(path: Path) -> dict[str, Any]:
    try:
        return torch.load(path, map_location="cpu", weights_only=True)
    except Exception as exc:  # cut short or damaged: PyTorch raises many kinds
        raise TrainingError(
            f"{path} cannot be read; delete it to continue from the checkpoint before it"
        ) from exc


def check_identity(saved: dict, ours: dict) -> None:
    """Refuse to continue a run whose config or data is not the checkpoint's."""
    changed = [key for key in {**saved, **ours} if saved.get(key) != ours.get(key)]
    if changed:
        raise TrainingError(
            f"changed since the last checkpoint: {', '.join(changed)}. "
            "Undo that, or start a new run with another run_dir"
        )

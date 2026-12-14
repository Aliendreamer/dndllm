"""Checkpoint files: `<run>/checkpoints/step-<n>.pt` (design D2, D5)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch

from dndllm.config_util import ConfigError
from dndllm.io import write_atomic
from dndllm.model.qwen3 import Qwen3
from dndllm.tokenizer.train import TOKENIZER_FILE, fingerprint
from dndllm.training.config import TrainConfig, TrainingError, load_config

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


WEIGHTS_IDENTITY = ("model", "tokenizer")  # what must match to use a checkpoint's weights


def model_weights(path: Path, ours: dict, what: str) -> dict[str, Any]:
    """A checkpoint's model weights; refused when it was trained with another model layout or
    tokenizer than `ours` (an identity, or just its `WEIGHTS_IDENTITY` keys)."""
    saved = load(path)
    theirs = saved.get("identity", {})
    differ = [key for key in WEIGHTS_IDENTITY if theirs.get(key) != ours[key]]
    if differ:
        raise TrainingError(f"{what} {path} was trained with another {' and '.join(differ)}")
    return saved["model"]


@dataclass
class RunModel:
    """A checkpoint's model, ready to answer, with its run's training config."""

    model: Qwen3
    cfg: TrainConfig
    device: str


def run_model(checkpoint: Path, train_config: Path, device: str) -> RunModel:
    """Load `checkpoint` with the training config of its run (phase6 design D3b); refused when
    the config is unreadable or names another model layout or tokenizer."""
    try:
        cfg = load_config(train_config)
    except (ConfigError, OSError) as exc:
        raise TrainingError(f"training config {train_config}: {exc}") from exc
    ours = {
        "model": cfg.result_fields()["model"],
        "tokenizer": fingerprint(cfg.tokenizer_dir / TOKENIZER_FILE),
    }
    model = Qwen3(cfg.model)
    model.load_state_dict(model_weights(checkpoint, ours, "checkpoint"))
    return RunModel(model.to(device).eval(), cfg, device)


def check_identity(saved: dict, ours: dict) -> None:
    """Refuse to continue a run whose config or data is not the checkpoint's."""
    changed = [key for key in {**saved, **ours} if saved.get(key) != ours.get(key)]
    if changed:
        raise TrainingError(
            f"changed since the last checkpoint: {', '.join(changed)}. "
            "Undo that, or start a new run with another run_dir"
        )

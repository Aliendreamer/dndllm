# Proposal

## Why

The model and the token files exist, but nothing trains one on the other. The proving run takes a
day or two of GPU time, so stopping, crashing and continuing must be safe before it starts. The
roadmap's Phase 3 asks for exactly that: a short run that trains, stops, resumes seamlessly, and
whose loss numbers check out by hand.

## What Changes

- `dndllm train --config configs/train/<name>.yaml` trains the model, or continues a stopped run.
- Training text is mixed as decided: 98% general (70/20/10 FineWeb-Edu, Cosmopedia, Gutenberg) and
  2% game text. Every slice is read once before any repeats.
- Checkpoints about every 15 minutes and on Ctrl-C, with exact resume. A changed config, model,
  tokenizer or token file is refused.
- Validation loss per source, and every number in one log file per run.

Out of scope: the live dashboard, sample generations and MLflow (Phase 4); the long run itself, and
starting a stage from another stage's weights (Phase 5).

## Capabilities

### New Capabilities

- `pretraining`: the training run — its config, data mix, checkpoints, validation and log.

### Modified Capabilities

None.

## Impact

- **Code:** new package `dndllm/training/`, a `train` command in `dndllm/cli.py`, and
  `configs/train/pretrain.yaml`.
- **Disk:** about 1.5 GB per checkpoint in `runs/` (git-ignored): the last two plus milestones.

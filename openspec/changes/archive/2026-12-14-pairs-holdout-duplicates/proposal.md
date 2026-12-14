# Proposal

## Why

Stage 3's held-out pairs score picks the checkpoint, but 119 of its 1,214 held-out pairs (about
10%) have an identical question and answer in the training pairs: the same creature or item in
another book (for example "What size is Cat?" in both the 2014 and 2024 books). The model is then
scored on answers it was trained on, so the score is too optimistic.

## What Changes

- A training pair whose question and answer match a held-out pair's (compared the way the Q&A build
  compares questions: normalised text, case ignored) is left out of training.
- The start report gives how many training pairs were left out this way.
- `runs/instruct/` (trained 2026-12-14) predates this: rerunning `configs/train/instruct.yaml`
  now trains on about 120 fewer pairs. README and ROADMAP say so.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `instruction-tuning`: held-out pairs are not trained on through a twin pair of another document.

## Impact

- `dndllm/training/pairs.py` (the split), `dndllm/training/loop.py` (start report), tests.
- README stage 3 section, ROADMAP follow-up line.

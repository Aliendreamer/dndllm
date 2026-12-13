# Proposal

## Why

Stage 1 is done: a 124M model pretrained on 2.5B tokens of mostly general English, with D&D
held-out loss 2.26. Stage 2 of the proving run (Phase 5) trains that model further on mostly game
text, to show that a domain stage teaches D&D and Cosmere without losing English. Training today
can only start from random weights, and the MLflow charts are flattened by the steep first few
hundred steps, so neither stage 2 nor its charts can run as they are.

## What Changes

- A training config can name a checkpoint to **start from** (`init_from`). The run takes only the
  model weights from it; the optimizer, the learning-rate schedule and the step count start fresh.
  The run is refused if the checkpoint's model or tokenizer differs from the run's.
- The starting checkpoint is part of the run's identity, so stop-and-continue works as today and
  changing the checkpoint between sessions is refused.
- New config `configs/train/domain.yaml`: from the stage 1 final checkpoint, 340M tokens (about
  5,200 steps, about 4 hours), 60% game text (each game text read about 15 times), peak learning
  rate 2e-4 after 200 warmup steps, validation every 200 steps, two extra D&D sample prompts.
- **Readable curves in MLflow**: besides the raw numbers, each run also gets a smoothed training
  loss (average of the last 100 steps) and copies of the training and held-out loss curves from
  step 500 on, all under `readable/`. They are computed from the run log when it is sent; the
  training loop and the run log do not change.
- README: how to start stage 2, and what to compare at the end.

Out of scope: Q&A training (stage 3), the D&D quiz (Phase 6), tokenizer changes, changes to the
data mix rules.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `pretraining`: a run can start from a trained model's weights; MLflow also gets the readable
  curves.

## Impact

- `dndllm/training/config.py` (new `init_from` field), `dndllm/training/loop.py` (start from the
  weights, identity), `dndllm/training/tracking.py` (readable curves), tests.
- New `configs/train/domain.yaml`; README "Train the model".
- Running stage 2 is a ~4-hour GPU job, started by the user after review.
- Stage 2's step-0 validation is the pretrained model scored on the current D&D held-out text: the
  baseline for stage 2 (the stage 1 figure 2.26 was on older D&D text).

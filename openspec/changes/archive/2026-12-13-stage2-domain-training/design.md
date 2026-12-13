# Design

## Context

- **Training today** (`dndllm/training/loop.py`, `train`): a run starts from random weights or,
  when its `run_dir` has a checkpoint, continues from it. A checkpoint holds the step, the model
  and optimizer state and the run's `identity` (the config fields that decide the weights, the
  tokenizer fingerprint, the token files); continuing with a different identity is refused
  (`check_identity`). The first thing a fresh run does is validate at step 0.
- **Learning rate** (`learning_rate`): linear warmup, then a cosine to a tenth of the peak,
  computed from the step, so a fresh step count gives a fresh schedule.
- **MLflow** (`dndllm/training/tracking.py`, `Tracker`): a background thread reads new lines of
  `metrics.jsonl` and sends them. Each session reads the log from its start and skips rows whose
  step was already sent (`sent` per kind in `mlflow.json`).
- **Stage 1 result**: `runs/pretrain/checkpoints/step-000038146.pt` (1.5 GB, model and
  optimizer), identity with tokenizer `ca1df91d982467ff…`, model `configs/model/small.yaml`.
- **Game text now**: dnd 4.31M, dnd_5etools 7.94M, cosmere 1.50M training tokens (13.75M).

## Goals / Non-Goals

**Goals:** start a run from the stage 1 weights safely; one config for stage 2; charts that show
progress after the early drop, for this and every later run.

**Non-Goals:** changing how the mix, resume or validation work; a separate fine-tuning command;
choosing what stage 3 starts from.

## Decisions

### D1. `init_from`: weights only, checked, part of the identity

- New optional config field `init_from` (a path). It is a location, like the folders, so the path
  itself is not in the identity; the file's SHA-256 is (`starting checkpoint`). Moving the file is
  fine; replacing it is refused when continuing.
- Used only when the run has no checkpoint of its own. The file is loaded, its saved identity's
  `model` and `tokenizer` are compared with the run's (a mismatch names them), and only its
  `model` state is loaded. Optimizer, step and trend start fresh, so `learning_rate` gives a fresh
  warmup and cosine.
- When the run has its own checkpoint, `init_from` is not loaded (the identity check still covers
  it through the hash).
- Hashing 1.5 GB takes a few seconds per session; accepted.

Alternatives: continuing the stage 1 run with a new config (refused by the identity check, and it
would carry the old optimizer and an almost finished schedule); a separate `finetune` command
(duplicates the loop and its resume logic).

### D2. Readable curves are made by the sender

The `Tracker` keeps the last 100 training losses of every `train` row it reads, including rows
already sent, so the average is the same after a restart or a catch-up. For each `train` row it
adds `readable/loss_avg100`; from step 500 on it also adds `readable/from_step_500/loss`,
`readable/from_step_500/loss_avg100`, and for each `val` row `readable/from_step_500/held_out/<source>`.
The constants (100, 500) are fixed in the code. The training loop and `metrics.jsonl` do not change.

Alternative: logging them from the training loop (puts chart logic in the code that must stay
fast and exactly resumable, and duplicates data in the log).

### D3. The stage 2 config

`configs/train/domain.yaml`, same model, data folders and general mix as stage 1:

| Setting | Value | Why |
| --- | --- | --- |
| `run_dir` | `runs/domain` | its own run |
| `init_from` | `runs/pretrain/checkpoints/step-000038146.pt` | stage 1 final weights |
| `total_tokens` | 340,000,000 | ~5,190 steps; 60% game = 204M = ~15 reads of 13.75M |
| `game_share` | 0.6 | user's choice (balanced) |
| `lr` | 0.0002 | a third of stage 1's peak (user's choice) |
| `warmup_steps` | 200 | ~4% of the run |
| `eval_steps` | 200 | ~26 validations |
| `milestone_steps` | 1000 | 5 kept checkpoints |
| sample prompts | the four of stage 1 + "A beholder is", "To cast a spell, a wizard" | show domain knowledge |

## Risks / Trade-offs

- **English gets worse** → the English held-out curve shows it; done-when allows under +0.1 over
  step 0. If it rises more, the next run lowers the game share or the learning rate.
- **Reciting book text** (15 reads of small sources) → the game held-out losses (text never
  trained on) rise when it memorizes; watch them in the readable curves.
- **The stage 1 checkpoint is deleted or replaced** → continuing is refused by the hash; the backup
  is in `~/projects/dndllm-weights/pretrain/`.

## Migration Plan

None: old runs and configs work unchanged (`init_from` is optional). Old runs' MLflow runs get the
readable curves only for rows sent after this change.

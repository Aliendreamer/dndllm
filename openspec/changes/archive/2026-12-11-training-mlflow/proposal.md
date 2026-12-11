# Proposal

## Why

A pretraining run takes about 27 hours, and today the only way to follow it is the terminal and a
raw log file. Phase 4 needs charts, sample text and a way to compare runs. The user chose MLflow
directly over a dashboard of our own (2026-12-11); it now runs at `http://mlflow.pcc.localhost`.

## What Changes

- `dndllm train` copies its run log to MLflow while it trains: one MLflow run per training run, with
  the config as parameters and loss, held-out losses, speed, GPU memory and hours left as charts.
- At every validation the model continues a few fixed prompts. The text goes to the run log and to
  MLflow.
- Training never waits for MLflow or stops because of it. What MLflow missed is sent later.
- `configs/train/pretrain.yaml` gains the MLflow address, the experiment name and the prompts.
- The planned Textual dashboard is dropped from the roadmap and the recorded decisions.

Out of scope: Q&A tracing (`qa-tracing`), MLflow's own login, starting the 27-hour run.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pretraining`: adds the MLflow view and sample text; the run log also holds samples and hours left.

## Impact

- **Code:** new `dndllm/training/tracking.py` and `dndllm/training/samples.py`; small changes in
  `dndllm/training/` (config, loop) and `configs/train/pretrain.yaml`.
- **Dependency:** `mlflow-skinny` replaces `mlflow-tracing`, which `qa-tracing` added.
- **Order:** starts after `qa-tracing` is committed, because both change `pyproject.toml` and the README.

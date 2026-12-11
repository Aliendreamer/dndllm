# Design

## Context

The loop writes every step and validation to `runs/<name>/metrics.jsonl`. On a resume, lines past the
checkpoint are dropped, and the repeated steps give the same losses (spec: Exact resume).

## Goals / Non-Goals

**Goals:** follow a run in the browser; read what the model writes; compare runs.

**Non-Goals:** controlling training from the browser; a live view of our own.

## Decisions

### D1. A background thread copies the run log

Every 10 seconds it reads new lines of `metrics.jsonl` and sends them. Rejected: sending from the
loop, which is simpler but loses numbers while MLflow is down and can stall a step; and a separate
command, which the user would have to remember to start.

### D2. The log stays the source of truth

`runs/<name>/mlflow.json` holds the MLflow run id and, per kind of line, the last step sent. It is
written after each successful send. Steps repeated after a resume are at or below that mark and are
skipped, so no step shows twice. A run that starts again from step 0 gets a new MLflow run.

Lines get a `time`, used as MLflow's timestamp: sending a line twice after a crash changes nothing.

### D3. MLflow problems never reach training

Errors in the thread are shown once and retried at the next turn. At the end, the last send gets at
most 30 seconds. Running the same command on a finished run sends what is missing.

### D4. Sample text

Four prompts of our own (no book text), 60 tokens each, drawn at temperature 0.8 from the 50 likeliest
tokens. The draw is made on the CPU with its own fixed seed: GPU random draws may be refused in our
repeatable mode, and training's random numbers stay untouched. Estimated at a few seconds per
validation; to be measured.

### D5. Settings

`mlflow_tracking_uri` and `mlflow_experiment` (both or neither), `sample_prompts` and `sample_tokens`.
They do not decide the weights, so they may change between a stop and a continue. The address
overrides MLflow's environment variable, as in `qa-tracing` D2, and usage reports are off.

### D6. `mlflow-skinny` instead of `mlflow-tracing`

Charts need the tracking client, which `mlflow-tracing` lacks. Both install into the same `mlflow`
folder, so only one may be present. `mlflow-skinny` includes tracing. Q&A tracing must be checked
again with it.

## Risks / Trade-offs

- Sample text may repeat book text, and MLflow has no login → keep the server on the local machine.
- Training and Q&A share one MLflow experiment, `dndllm` (the user's choice); `configs/qa.yaml` names
  it by its id, 4 → it must not be deleted.

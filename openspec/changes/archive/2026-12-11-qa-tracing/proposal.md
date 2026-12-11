# Proposal

## Why

A Q&A run makes thousands of model calls, and the only views of them are `pilot.txt` and the
drop counts. MLflow on the local stack (tech-stack decision 3) can show each call with its prompt,
reply, tokens and dropped pairs.

## What Changes

- `dndllm qa pilot` and `dndllm qa build` send one MLflow trace per document the model is asked
  about: the document, the chat request, and the check of its reply.
- `configs/qa.yaml` gains `mlflow_tracking_uri` and `mlflow_experiment_id`. Without them nothing
  is traced.
- Documents answered from stored replies are not traced: a rebuild would repeat about 35,000
  traces without one model call.
- Document text now also goes to the configured MLflow server.

Out of scope: the training loop, `model ollama-check`, evaluation.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `qa-pairs`: adds tracing; Model-written pairs lets document text go to the configured MLflow
  server as well.

## Impact

- **Code:** new `dndllm/qa/tracing.py`; small changes in `dndllm/qa/` (build, client, config) and
  `dndllm/cli.py`.
- **Dependency:** `mlflow-tracing`, imported only when tracing is configured.
- **Cache and pairs:** unchanged; stored replies stay valid.

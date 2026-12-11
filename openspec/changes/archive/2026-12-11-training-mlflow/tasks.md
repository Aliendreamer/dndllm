# Tasks

Starts after `qa-tracing` is committed.

## 1. Run log and settings (spec: Run log)

- [x] 1.1 The four settings in `TrainConfig` (D5). Verify with tests: bad values name the field; changing
  them does not refuse a continue.
- [x] 1.2 `time` on every line and `hours_left` on step lines, with tests.

## 2. Sample text (spec: Sample text)

- [x] 2.1 `dndllm/training/samples.py` (D4), called at validation. Verify with tests: same weights same
  text; a run with prompts ends with the same weights as one without.

## 3. MLflow (spec: Run shown in MLflow)

- [x] 3.1 Replace `mlflow-tracing` with `mlflow-skinny` (D6). Verify: the Q&A tracing tests pass, and one
  real trace arrives.
- [x] 3.2 `dndllm/training/tracking.py` (D1–D3). Verify with tests against a fake client: numbers sent,
  server down then back, finished run sent later, resume sends each step once, start over.
- [x] 3.3 With the real MLflow and the GPU, about 5 minutes, after asking: charts and text show in the
  browser; stop and continue; MLflow stopped and started; the cost in speed. Record in `notes.md`.

## 4. Docs and gates

- [x] 4.1 README, ROADMAP Phase 4, and the Serena decisions (Textual dropped, MLflow's address).
- [x] 4.2 `uv run ruff check`, `uv run ruff format --check dndllm`, `uv run pytest` and cspell on the
  changed files are green.

## Workflow follow-up

- Simplify pass, code review, user approval, then archive and commit

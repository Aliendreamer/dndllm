# Tasks

## 1. Config and data (spec: Training run configured by file, Data mix)

- [x] 1.1 `TrainConfig`, its loader and `configs/train/pretrain.yaml`. Verify with tests: loads; bad
  values name the field.
- [x] 1.2 The data mix (D1). Verify with tests: shares, no early repeats, same step same data.

## 2. Saving (spec: Exact resume, Run log)

- [x] 2.1 Checkpoints (D2, D5) and the metric log (D3). Verify with tests: pruning, changed identity,
  unreadable file, dropped lines.

## 3. The loop (spec: Exact resume, Trustworthy numbers, Validation per source)

- [x] 3.1 The loop and `dndllm train`. Verify with CPU tests: resume equals uninterrupted, Ctrl-C,
  hand-checked loss, split batch, bad loss, validation, lock, clean CLI errors.
- [x] 3.2 On the GPU (about 10 minutes): speed, memory, resume equals uninterrupted. Record in
  `notes.md` and set the batch size from it.

## 4. Gates

- [x] 4.1 README section; `uv run ruff check`, `uv run ruff format --check dndllm`, `uv run pytest`
  and cspell on the changed files are green.

## Workflow follow-up

- Simplify pass, code review, user approval, then archive and commit

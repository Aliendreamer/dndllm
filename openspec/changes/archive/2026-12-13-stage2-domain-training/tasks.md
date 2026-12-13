# Tasks

## 1. Start from a trained model (spec: Start from a trained model; design D1)

- [x] 1.1 Config: optional `init_from` path, kept out of the identity's fields like the folders.
  Verify tests: a config with and without it parses; a non-string value is refused naming the
  field.
- [x] 1.2 Identity: `starting checkpoint` = SHA-256 of the `init_from` file when set. Verify
  tests: continuing with a different starting file is refused naming it; moving the same file to
  another path is accepted.
- [x] 1.3 Loading: a run with no checkpoint of its own loads only the model weights from
  `init_from`, after checking the saved `model` and `tokenizer` identity. Verify tests on a tiny
  CPU run:
  - run B started from run A's final checkpoint scores at step 0 exactly what A's model scores;
  - B's step count starts at 0 and its first learning rate is the warmup's first;
  - a starting checkpoint with another model shape or tokenizer is refused naming it;
  - a missing or unreadable starting file is refused naming the file;
  - B stopped and continued gives the same losses as B uninterrupted.

## 2. Readable curves (spec: Readable curves; design D2)

- [x] 2.1 The sender adds `readable/loss_avg100` for every train row, and the
  `readable/from_step_500/…` copies of loss, smoothed loss and held-out losses from step 500.
  Verify tests with a fake MLflow client:
  - the average of the first rows uses the rows so far, later ones the last 100;
  - rows before step 500 have no `from_step_500` copies, rows from 500 have all of them;
  - a sender that restarts mid-log sends the same smoothed values as one that never stopped.

## 3. Stage 2 config and docs (design D3)

- [x] 3.1 `configs/train/domain.yaml` as in D3. Verify: it parses (`uv run python -c` with
  `load_config`), `total_steps` is about 5,190, and the game share gives ~15 reads per game text.
- [x] 3.2 README "Train the model": starting stage 2 (tmux, the command), that its step-0 held-out
  numbers are the pretrained model's baseline, and what "done" looks like (game held-out clearly
  down, English up by less than 0.1). Verify by reading it.

## 4. Checks

- [x] 4.1 A short real check on the GPU (a few minutes, `--stop-at` a few steps, or the user's go
  for it): the stage 2 run loads the stage 1 weights, its step-0 English held-out is close to the
  stage 1 final (3.09), and it saves and continues. Then remove that run folder.
- [x] 4.2 Quality gates: `uv run pytest`, `uv run ruff check`, `uv run ruff format --check` on the
  changed files. Verify all green.

## Workflow follow-up

- User review, archive, commit.
- The user starts the full stage 2 run (~4 hours) and compares the end numbers with step 0.

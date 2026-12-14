# Tasks

## 1. Leave out twins of held-out pairs (spec instruction-tuning: Held-out pairs)

- [x] 1.1 The split drops training pairs whose (question, answer) equals a held-out pair's under the
  Q&A build's normalising, case ignored, and counts them. Verify tests: a twin in another document
  is dropped, a same question with another answer is kept, the count is returned; on the real
  partial pairs the count is about 119.
- [x] 1.2 The start report gives the count. Verify the tiny-run start report test.
- [x] 1.3 README stage 3 and ROADMAP: the rule, and that `runs/instruct/` predates it. Verify by
  reading.

## 2. Integration

- [x] 2.1 `uv run ruff check` and `uv run pytest` green, output seen.

## Workflow follow-up

- After the user approves: archive the change, commit.

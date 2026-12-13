# Tasks

## 1. Partial pairs (spec qa-pairs: Partial pairs without the model; design D1)

- [x] 1.1 A `partial` path over training documents only that reuses the checking and tagging of
  `document_pairs` but, for a document without a stored reply, skips the model step (no placeholder
  reply, no cache write, no trace, not counted as asked). Verify tests with
  fixture documents and a fake cache:
  - stored reply → its kept model pairs plus template pairs; no stored reply → template pairs only;
  - quiz and validation documents give no pairs;
  - the client is never asked (an unreachable server still completes);
  - the reply cache file is byte-identical before and after.
- [x] 1.2 `dndllm qa partial` writes `data/qa/pairs-partial.parquet` atomically with the full
  build's schema and prints documents with and without a stored reply and pairs by origin, system
  and edition. Verify CLI test: the file is written, `pairs.parquet` and `quiz.parquet` beside it
  are byte-identical before and after.
- [x] 1.3 README Q&A section: what the partial file is and when to use it. Verify the documented
  command runs as written on the real data (CPU, no model) and report its counts.

## 2. Pairs settings (spec instruction-tuning: Pairs in the training config, Quiz pairs are never trained on, Pairs file is part of the run; design D6)

- [x] 2.1 Config fields `pairs`, `pairs_share`, `pairs_holdout`, `sample_questions`,
  `answer_tokens`, all optional. Verify tests: valid configs parse; a share or hold-out outside 0–1,
  a malformed sample question, and `pairs_share` without `pairs` are refused naming the field; a
  config without them parses to the same result fields as before.
- [x] 2.2 Run identity gains the pairs file's SHA-256 and the pairs settings when `pairs` is set.
  Verify tests: continuing after the pairs file changes is refused naming it; a run without pairs
  keeps its old identity (an existing checkpoint continues).

## 3. Conversations and packing (spec: Chat format, Packed conversations, Held-out pairs, Every pair read equally often; design D2, D3, D5)

- [x] 3.1 Pair → conversation text and token ids with the answer mask (answer + `<|im_end|>`).
  Verify tests with the real tokenizer's special tokens (tiny test tokenizer if the real one is
  encrypted): exact text for a 2024, a `both` and a Cosmere pair; masked positions are exactly the
  answer and its marker.
- [x] 3.2 Load the pairs file: refuse missing file, no training pairs, any `quiz` pair; split
  held-out documents by seeded hash; refuse when none is held out. Verify tests: the refusals name
  the file or `pairs_holdout`; the same seed and file give the same held-out documents; no document
  has pairs on both sides.
- [x] 3.3 Pack conversations (seeded order) whole into `context + 1` windows with masks; pad with
  non-counted `<|endoftext|>`; leave out and count conversations longer than a window. Verify
  tests: no conversation crosses a window; pad does not count; the too-long count is reported.
- [x] 3.4 The packed windows join `Mix` as the `pairs` stream with `pairs_share`; text streams get
  `1 - pairs_share`. Verify tests: block counts match the shares; over one pass every pair window is
  read once; a config without pairs gives the identical window sequence as before.

## 4. Training with answer-only loss (spec: Answer-only loss, Held-out pairs, Answer samples; design D4, D5)

- [x] 4.1 Masked loss: with pairs, each window's loss is the mean over its counted tokens and the
  step's loss the mean over its windows; without pairs the old path is used. Verify tests: changing
  logits of masked positions leaves the loss unchanged; over uneven windows the step loss equals the
  mean of the per-window means; a text-only tiny run's losses equal those before the change.
- [x] 4.2 Validation scores held-out pairs (answer tokens only, at most `eval_windows` windows) as
  `pairs`, logged, printed and sent to MLflow (raw and readable). Verify tests on a tiny CPU run:
  the `val` row holds `pairs`; the console line shows it; the fake MLflow client receives it.
- [x] 4.3 Answer samples (new greedy function; `continue_text` unchanged): each configured
  question and the first few held-out pairs in seeded order, in the chat format, stopped at
  `<|im_end|>` or `answer_tokens`, written with the expected answer (held-out pairs) to the run log,
  console and MLflow. Verify tests: the same weights give the same answers; answering leaves the
  weights unchanged; the stop marker ends it; the same held-out pairs are sampled every validation.
- [x] 4.4 Start report: pairs used, held-out documents and pairs per system (naming systems with
  none held out), conversations left out as too long, passes over the pairs the run will make. Verify test on a tiny run's console output.
- [x] 4.5 Exact resume with pairs. Verify test on a tiny CPU run: stopped and continued gives the
  same losses (training and held-out pairs) as uninterrupted.

## 5. Stage 3 config and docs (design D7)

- [x] 5.1 Write the partial pairs on the real data (task 1.3), measure their token count, then
  write `configs/train/instruct.yaml` (from the stage 2 model, pairs share 0.8, lr 1e-4, ~3 passes,
  frequent validation, sample questions). Verify: `parse_config` accepts it and a CPU dry check of
  the start report shows the expected passes and step count.
- [x] 5.2 README "Train on the Q&A pairs (stage 3)": commands, time, what the pairs score and the
  answer samples mean, how to pick the checkpoint. Verify the commands match the CLI help.

## 6. Integration

- [x] 6.1 Quality gates: `uv run ruff check` and `uv run pytest` green, output seen.

## Workflow follow-up

- The user starts the stage 3 GPU run (short) and reads the answer samples and scores.
- After the user approves: update ROADMAP with the result, archive the change, commit.

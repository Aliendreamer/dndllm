# Design

## Context

See proposal.md for why. What the change builds on:

- **Tokenizer**: already has `<|im_start|>`, `<|im_end|>` and `<|endoftext|>` as special tokens
  (the Qwen chat markers), so no tokenizer change or re-tokenizing is needed.
- **Pairs**: `dndllm.qa.build` makes template pairs (no model) and model pairs (through the reply
  cache) per document, checks and tags them, and writes `pairs.parquet` / `quiz.parquet` only after
  every document has a reply. Today: ~58,000 template training pairs (all D&D: 9.3k 2014, 10.1k
  2024, 38.9k `both`), 5.8k template quiz pairs, ~310 stored replies from the pilot (measured later: only 8 still apply to training documents). Cosmere has
  no template pairs; its only pairs are pilot model pairs. Pair questions do not name the edition.
- **Trainer** (`dndllm.training`): windows of `context + 1` token ids drawn from streams by share
  (`Mix`, repeatable from the seed); loss is mean cross-entropy per micro-batch divided by
  `accumulate`; validation scores each source's held-out windows; samples continue text prompts;
  identity (config result fields + token file hashes + `init_from` hash) guards continuing.
- Model: 124M, context 2,048. Stage 2 model: `runs/domain-short/checkpoints/step-000001000.pt`.

## Goals / Non-Goals

**Goals:** one trainer for all stages; a stage 3 run that is repeatable and continuable exactly
like stages 1–2; a run without pairs behaves bit-for-bit as before.

**Non-Goals:** attention masks between packed conversations; multi-turn conversations; Ollama
chat template and terminal chat (Phase 6); learning-rate or mix tuning beyond a first config.

## Decisions

**D1. Partial pairs reuse the build, with a read-only cache.** `dndllm qa partial` runs the same
per-document path as `qa build` (templates, stored reply, check, dedupe, tags) but over training
documents only, without the model: a document without a stored reply skips the model step
entirely (no placeholder reply, so nothing reaches the reply cache, no trace, not counted as asked)
and gets its template pairs only. It writes `data/qa/pairs-partial.parquet` atomically, with the full build's
schema, and reports documents with and without a stored reply. *Alternative:* a
`--templates-only` flag on `qa build` — rejected: it would write the full build's file names, the
very confusion the spec rules out.

**D2. Chat format (Qwen/ChatML).**

```
<|im_start|>system\nD&D 5e 2024<|im_end|>\n<|im_start|>user\n{question}<|im_end|>\n
<|im_start|>assistant\n{answer}<|im_end|>\n<|endoftext|>
```

System line: `{system} {edition}`; edition `both` → `D&D 5e 2014 and 2024`; empty edition (Cosmere)
→ the system alone. Counted tokens: the answer and its `<|im_end|>`. The same format is what the
Phase 6 Ollama template will use, so the export needs no other format. *Alternative:* plain
`Q: … A: …` text — rejected: the markers are already in the tokenizer and Ollama expects them.

**D3. Conversations are tokenized at run start, packed once.** The pairs file is read, held-out
documents split off (D5), each conversation tokenized (seconds for 60k short texts), shuffled with
the seed and packed greedily into windows of `context + 1` ids with a parallel target mask;
the end of a window is padded with `<|endoftext|>` that does not count. The packed windows form one
stream in `Mix`, which already permutes a stream's windows per pass from the seed: each pass reads
every window, so every conversation, once (spec: every pair read equally often), and resume stays
exact because nothing depends on state. Packing once (not per pass) keeps a pass's neighbours
fixed; acceptable for a proving run. *Alternative:* write pair tokens to token files via
`dndllm tokens` — rejected: adds a build step and a file format for data that takes seconds.

**D4. Masked loss, each window weighs the same.** Windows carry a mask; targets outside it are set
to the ignore index. With pairs configured, each window's loss is the mean over its counted tokens,
and the step's loss is the mean over its windows (per micro-batch: sum of window means, divided by
the step's window count). A stat answer counts a few dozen tokens while a text window counts
2,048: a token average would let the 20% text windows carry most of the gradient, so `pairs_share`
would not mean what it says. With per-window means, the window share is the loss share. Without
pairs, the existing mean-per-micro-batch path stays as it is, so text-only runs are unchanged to the
last bit (it is the same quantity when every token counts). Held-out pairs are scored the same way.
*Alternative:* token average (common in SFT libraries) — rejected for the reason above.

**D5. Held-out pairs by document.** The `pairs_holdout` share of the documents (rounded) with the
lowest `sha256(seed:pairs-holdout:id)` is held out. The salt matters: the document builds rank by
`sha256(seed:id)` and hold out the lowest, so a pairs file's training documents are the high ones
under that hash; without a salt of its own, seed 1234 held out 18 documents instead of 140 (found
when measuring the partial pairs). An exact count instead of a threshold keeps the size from
depending on the draw. Splitting by document, not by pair, keeps a monster's AC
question from being trained while its HP question is scored. At most `eval_windows` packed
held-out windows are scored, shown as `pairs` beside the text sources. No held-out document at all
refuses the run; a system with none held out (Cosmere has only a few pilot documents) is accepted
and named in the start report. A monster or spell in both a 2014 and a 2024 book is two documents
(their stats may differ), so one can be trained while the other is held out; accepted. The quiz pairs are not read
at all (refused if present, spec).

**D6. Config.** New optional fields: `pairs` (path), `pairs_share` (0–1), `pairs_holdout` (0–1),
`sample_questions` (list of `{system, edition, question}`), `answer_tokens`. `pairs_share` scales
the existing text shares: text gets `1 - pairs_share`, split as today between general and game.
`pairs`, its file hash, `pairs_share` and `pairs_holdout` join the run identity; samples do not.
`total_tokens` keeps its meaning (all windows), so a config states how many passes over the pairs
it makes in a comment, as `domain.yaml` does for game text.

**D7. First config `configs/train/instruct.yaml`.** From the stage 2 model; pairs share 0.8;
learning rate 1e-4 (half of stage 2's), short warmup; about 3 passes over the training pairs. The
partial pairs are ~3M tokens, so this is a few hundred steps, roughly 10–20 minutes; validation
often (every ~25 steps) so a turn in the held-out pairs score is seen. Exact numbers are set from
the measured pairs size when the config is written. Configured sample questions (a few D&D 2014 and
2024 stat questions and one Cosmere question) show recall and the answer format; the held-out pair
samples (D8) show answers about entities never trained on.

**D8. Answer samples are greedy, with their own function.** A new function answers a chat prompt
greedily and stops at `<|im_end|>` or `answer_tokens`; `continue_text` (temperature sampling, stops
at `<|endoftext|>`) stays as it is for text prompts. Besides the configured questions, the first few
(e.g. 4) held-out pairs in seeded order are answered at every validation, shown with the expected
answer.

## Risks / Trade-offs

- [Template pairs are one style: short stat facts] → The first model will answer stat questions,
  not explain rules; the full Q&A run adds the `explain` pairs. Accepted: this run proves the path.
- [Packed conversations can attend to earlier ones in the same window] → Each is closed by
  `<|im_end|>` and `<|endoftext|>`, as documents are in pretraining; common practice for small runs.
- [Memorizing: stage 2 began memorizing after ~3 reads] → Validate often, keep milestones, and pick
  the checkpoint by the held-out pairs score, not the last step.
- [Forgetting English and game text] → 20% text in every step, and the held-out text scores stay
  on the board beside the pairs score.
- [The chat markers are new to the model: stages 1–2 never saw `<|im_start|>` / `<|im_end|>`, so
  their embeddings are untrained] → 3 passes is a first guess; the answer samples show whether it
  learns the format and stops at `<|im_end|>`; more passes or a higher rate is a config change.
- [Cosmere has no partial pairs: measured 2026-12-13, the partial file is 58,261 D&D template pairs
  and 13 model pairs; most pilot replies were for an older prompt or changed document text] → The
  first stage 3 model learns D&D stat answers only; a Cosmere sample question shows what it does
  untaught. Noted in the README.

## Migration Plan

Additive: existing configs have no pairs fields and run as before. No data migration.

# dndllm Roadmap

## Goal

Train our own D&D language model **from scratch** on our own machine, the
way [Lyra](https://github.com/luka0x12/Lyra) did on a single 8 GB GPU, and
build the tools to watch it learn and judge the results.

The end result is a model that writes in a tabletop-fantasy voice and
answers questions about the systems it was trained on (rules, monsters,
spells, lore) in a chat.

**Scope:** the name is `dndllm`, but the model covers more than one game:

- **D&D 5e, 2014 and 2024 rules** (first);
- **Cosmere books** (next);
- **other systems later**.

The pipeline is built system-agnostic, so adding a system means adding a
source, not changing code.

Technology choices are still open. Each phase decides its own when we get
there.

## What we start with

- **Hardware:** RTX 5070 Laptop GPU (8 GB VRAM), 64 GB RAM, 12 CPU
  threads, ~650 GB free disk, WSL2.
- **D&D data** (in `DndMcpAICsharpFun/books/`, read-only to us):
  - full text of 19 books, already extracted from PDF (~3M unique words,
    ~4M tokens);
  - 18,043 structured entries (monsters, spells, rules, lore, items, ...).
- **The key fact:** 4M tokens is far too little to learn English from.
  Lyra used 6.4B. So general text teaches the model language, and the
  books teach it D&D.

## Next step (resume here)

Phases 1 and 2 are done: the documents, tokenizer and token files are on disk (2.64B tokens,
5etools included; change `5etools-documents` archived 2026-12-07). The Q&A generator is built
and piloted on 50 documents; its full run (about 24 h of GPU for D&D and Cosmere, about 29 h more
for 5etools) has not been done yet. Decided on 2026-12-07, in this order, each its own OpenSpec
change:

1. ~~**5etools Q&A pairs**~~ done (change `5etools-qa`, archived 2026-12-07): the 5etools
   documents are a third Q&A input, with an adventure prompt.
2. ~~**5etools stat blocks**~~ done (change `5etools-stat-blocks`, archived 2026-12-09): 2,262
   monsters, 40 spells and 666 items the canonical entities do not cover, as documents with
   template fact pairs (`data/dnd_5etools/fields.jsonl`); 5etools tokens 6.8M → 7.9M.
3. ~~**Shared-code cleanup**~~ done (change `shared-document-code`, archived 2026-12-10): the
   header, document id, document fields, report lines and CLI test helper are shared.
4. ~~**Phase 3**~~ done: the model (change `qwen3-model`, archived 2026-12-10), with proof that
   Ollama runs it, and the training loop (change `training-loop`, archived 2026-12-11). A stopped
   and continued run ends exactly like an uninterrupted one; the proving run would take about
   27 hours.
5. ~~**Phase 4**~~ done (change `training-mlflow`, archived 2026-12-11): training sends its numbers
   and sample text to MLflow, in the `dndllm` experiment.
6. **Next: Phase 5**, the proving run (about 27 hours of GPU, only with the user's go-ahead).

**To try before the full Q&A run: a strong local model as the Q&A judge.** The judge pass was
turned down on 2026-12-06 (`mem:decisions/phase-1-data`, decision 6) because the generator would
judge its own pairs: twice the GPU time, and it approves its own mistakes. A different, much
stronger model removes the second problem. Candidate (added 2026-12-07, from a user-shared post):
Qwen4-35B-A3B (35B MoE, 3B active), with its expert layers in system RAM and only attention and the
KV cache on the GPU (llama.cpp `--cpu-moe`). The post claims about 33–47 tok/s on a 12 GB RTX
3060 with a 3.25-bit ISTA-DASLab GSQ-RCO quant (15.5 GB). To check first:
- A GSQ-RCO quant exists for Qwen4: only Qwen3.6-35B-A3B and Qwen3.8-27B ones were found on
  2026-12-07; otherwise use a standard GGUF (e.g. Unsloth Q4_K_M or smaller).
- It fits our 8 GB GPU (not 12 GB) with a short context (documents ≤ ~13k tokens; 1M is not
  needed); WSL has 47 GB RAM, so the experts fit.
- Runtime: per-tensor offload needs llama.cpp's `llama-server`, not the PCC Ollama. It cannot run
  while Ministral holds the GPU, so judging is a separate pass after generation.
- Speed and agreement: judge the 50-document pilot and compare with the user's own reading.

If it works: add the judge after the quote-backed check (decision 6, option C, with a different
model) in its own change.

## Phases

### Phase 0: Foundations

Set up the project skeleton, the environment, and GPU access.

- Decide the core tech stack.
- Confirm the GPU trains a toy model end to end.
- Decide where data, checkpoints and runs live (kept out of git).

**Done when:** a tiny model trains on the GPU and its loss goes down.

### Phase 1: Data

Get all the training text into a form the model can use.

- Build a **system-agnostic** book pipeline: it reads "a book from
  system X" (D&D 2014, D&D 2024, Cosmere, …), not a format hard-wired to
  one source.
- Prepare the D&D books: one clean copy per book (no duplicates), front
  matter and junk removed, and a held-out slice for validation.
- Add the Cosmere books through the same pipeline. Open question: RPG
  rulebooks, Sanderson novels, or both.
- Tag every document and Q&A pair with its **system and edition** (for
  example `D&D 2024`, `Cosmere`), so the model never mixes rules between
  systems.
- Get a general English corpus (on the order of billions of tokens).
- Turn the structured entries into question-and-answer pairs for later.

**Done when:** clean D&D text, general text, and Q&A pairs exist on disk,
with held-out validation sets.

### Phase 2: Tokenizer

Train our own tokenizer on general text plus **every system's text
(D&D and Cosmere) from day one**, so names like "Tiamat", "Roshar" and
"spren" and notation like "1d8" are handled well. Adding a system's text
later would mean retraining the tokenizer and re-tokenizing all data.

**Done when:** the tokenizer is trained, and all data is tokenized and
stored ready for training.

### Phase 3: Model and training loop

Write the model and the training code ourselves.

- A GPT-style decoder model.
- A training loop with mixed precision, checkpointing and resume.
- Checkpointing and resume tested before any long run. Lyra's bug list
  included a stale-checkpoint resume and a loss display 8x too high.

**Done when:** a short run trains, stops, resumes seamlessly, and its loss
numbers check out by hand.

### Phase 4: Observation tools

See what's happening, with MLflow instead of a dashboard of our own (decided 2026-12-11).

- A live training view in MLflow: loss, learning rate, speed, VRAM, time left.
- Metric logs saved per run, as the single source of truth.
- Sample generations at each checkpoint, to watch it learn.
- Separate validation scores on general text and on D&D text.
- A way to compare runs side by side.

**Done when:** we can watch a run live and compare two runs afterwards.

### Phase 5: Proving run (small model)

Train a small model (~125M parameters, ~2.5B tokens, ~1–2 days) through
all three stages:

1. **Pretrain** on general text, so it learns English.
2. **Domain training** on the D&D books mixed with some general text, so
   it learns D&D.
3. **Instruction tuning** on the Q&A pairs, so it answers like an
   assistant.

**Done when:** the whole pipeline works, D&D scores improve in stage 2, the
model answers simple D&D questions coherently, and the measured speed
gives a known time estimate for the full run.

### Phase 6: Evaluation and chat

- A chat interface in the terminal.
- A D&D quiz scored on held-out entries: monster AC and HP, spell levels,
  and so on.
- Spot-checks for made-up rules.

**Done when:** we have a scorecard and can talk to the model.

### Phase 7: Full run (Lyra-size)

Scale up to ~350M parameters and ~6–7B tokens, with the same code and
pipeline. This takes days to a week of GPU time. Re-run stages 2–3 and the
evaluations.

**Done when:** the full model beats the proving model on our scorecard.

### Later (optional)

- More game systems through the same pipeline (re-tokenize if the new
  system's vocabulary is poorly covered).
- Better Q&A data (paraphrased or generated questions).
- 5etools fluff text (creature lore), magic item variants, and the other 5etools categories
  (feats, backgrounds, …) are not read yet; lair actions and regional effects are not rendered.
- Longer context.
- Hook the model into the `DndMcpAICsharpFun` app or its Grafana
  monitoring.

## Ground rules

- **Prove small before going big.** No multi-day run until the small run
  passes its checks.
- **Trust the numbers.** Every metric has to be correct and comparable
  across runs.
- **The source material stays private.** The D&D and Cosmere books are
  copyrighted. Processed
  data, checkpoints and weights stay local and are never pushed or
  published. Only code and docs go in git.

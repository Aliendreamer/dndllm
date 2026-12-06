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

The OpenSpec change `5etools-documents` is built and checked, but not yet archived or
committed. The user approved the spot-check documents on 2026-12-06. What is left, in order:

1. Run `uv run dndllm tokens build --source dnd_5etools` (CPU, about a minute; writes only
   `data/tokens/dnd_5etools/`). Check `dndllm tokens status` shows it done and the other
   sources unchanged, and put the token counts in the change's `notes.md` (task 6.4).
2. Simplify, then review the code (`dndllm/fivetools/`, the CLI command, the tests).
3. Re-run the gates. Report to the user with a file-by-file guide to the code.
4. After the user approves: archive the change, then commit. The new
   `sources/5etools/*.json` and `data/dnd_5etools/` are encrypted by git-crypt.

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

Build the tools to see what's happening.

- A live training view: loss, learning rate, speed, VRAM, time left.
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
- **To discuss:** stat blocks of the creatures that appear only in adventures. The 5etools
  adventures name 672 embedded stat blocks (`Stat block: <name>`). Their full text is in the
  5etools bestiary, which we do not read yet. Most of these creatures (goblins, wights, …) are
  already in the canonical D&D data, so only the adventure-only ones would add anything.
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

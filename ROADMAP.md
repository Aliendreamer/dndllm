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
6. **Phase 5**, the proving run (only with the user's go-ahead for long GPU runs).
   - ~~Stage 1 (pretrain)~~ done 2026-12-13: 2.5B tokens, 38,146 steps; final held-out loss
     English 3.09, D&D 2.26, 5etools 2.55, Cosmere 2.85 (`runs/pretrain/`, checkpoint
     `step-000038146.pt`, backed up in `~/projects/dndllm-weights/pretrain/`).
   - ~~Stage 2 (domain training)~~ done 2026-12-13 (change `stage2-domain-training`, archived
     2026-12-13; config `configs/train/domain.yaml`). A first run reading the game text 15 times
     began memorizing it after about 3 reads (game held-out scores lowest at step 1,000, rising
     after). The shorter run (`runs/domain-short/`, 1,400 steps, about 4 reads, ~1 h) was
     best at step 1,000: D&D 1.954, 5etools 2.316, Cosmere 2.415, English 3.168 (step 0: 2.241,
     2.545, 2.848, 3.092). `step-000001000.pt` is the stage 2 model, backed up in
     `~/projects/dndllm-weights/domain/`. Not registered in MLflow's model registry (decided
     2026-12-13; may revisit).
   - ~~Stage 3 (instruction tuning)~~ done 2026-12-14 (change `stage3-instruction-tuning`,
     archived 2026-12-14; config `configs/train/instruct.yaml`). Trained on the partial pairs
     (`dndllm qa partial`: 57,060 pairs, almost all D&D template stat facts; most stored pilot
     replies no longer apply, so no Cosmere), 80% conversations + 20% text, 180 steps (~3 passes,
     ~10 min). Held-out pairs (2% of documents) 1.63 → 0.235, flat from step 40; English 3.17 →
     3.21. The model answers in one sentence in the pairs' wording and stops, recalls trained
     facts (Owlbear AC 13, Longsword 1d8) and understands rewordings ("How tough is an owlbear to
     hit?" → its AC), but gives plausible wrong numbers for held-out entities, although their stat
     blocks were in the stage 2 text: at 124M, reading does not become answerable facts.
     `runs/instruct/checkpoints/step-000000180.pt` is the stage 3 model, backed up in
     `~/projects/dndllm-weights/instruct/`. Phase 5's "answers simple D&D questions coherently"
     is met for the format; exact facts are the open problem for Phases 7–8.
   - ~~Held-out twins~~ done 2026-12-14 (change `pairs-holdout-duplicates`): 119 of the 1,214
     held-out pairs had an identical question and answer in training (the same entity in another
     book), making the held-out score optimistic; such training pairs (128) are now left out.
     `runs/instruct/` predates the rule. The full Q&A run (and the judge decision) is still to
     do; stage 3 then reruns on `pairs.parquet` with a config change.
   - Next (decided 2026-12-14): Phase 6 before the full Q&A run.
8. **Phase 6: quiz and chat** (change `phase6-quiz-and-chat`): `dndllm quiz` scores a checkpoint
   with our own code (quiz pairs of quiz documents with expected facts; DndMcpAICsharpFun's 124
   chat-eval questions with its FactMatcher rule; spot-checks), report file + MLflow `dndllm-quiz`;
   `dndllm model ollama-load` puts a checkpoint in Ollama with the chat template, so chat is
   Ollama's own (no chat code of ours, user's choice).
9. ~~**Phase 6: quiz and chat**~~ done 2026-12-14 (change `phase6-quiz-and-chat`). Stage 3
   baseline: 33% of quiz pairs (exact numbers 2–25%, common values 50–75%), 0/124 of the app's
   questions; made-up things get confident made-up stats. Ollama answers word for word as our code.
10. **Goal decided 2026-12-14: the model replaces Ministral in the DndMcpAICsharpFun app** (it
    chooses the app's tools itself, reads their results, answers from them). Three changes, in
    order, each scored with the app's 124 questions:
    1. **Long context** (change `long-context`): 2,048 → 8,192 tokens, the app's size; rotary base
       10,000 → 500,000, about 100M tokens continued from the stage 2 model (`runs/long/`).
       **Done 2026-12-14:** 1,526 steps, about 2.3 h; chosen checkpoint the final
       `step-000001526.pt` (backed up in `~/projects/dndllm-weights/long/`). English by quarter of
       the 8,192 window 3.70 | 3.64 | 3.62 | 3.63 (step 0: 4.41 → 5.08, getting worse further in).
       At 2,048 tokens against stage 2: fineweb 3.17 (3.19), cosmopedia 2.36 (2.39), gutenberg 4.46
       (4.58), dnd 1.98 (1.95), 5etools 2.34 (2.32), cosmere 2.46 (2.42). Find the number 72% at
       the end (0% at step 0; 67–89% from step 400 on, 2 passages per cell so ±11 points per
       passage); at 8,000 tokens it finds the number at 90% depth, sometimes at 50%, rarely at 10%.
    2. **Tool calls and answering from results:** trained on conversations recorded from the app
       with Ministral (our own questions, never the eval cases), Qwen3 `<tool_call>` format,
       many wordings per question; "not in the results" when it is not.
       Built in change `tool-calls` (README, Tool conversations): question batches, a recording relay,
       conversations, training input, held-out check.
       Done 2026-12-15 (700 questions, 614 conversations, 500 steps): valid tool call 100%, same
       tool 90%, answer 79% on 62 held-out conversations. Not good enough for the app yet: rules
       1 of 6, made-up names 1 of 4, and it searches entities for almost everything.
       Next, change `tool-choice`: a stricter answer score (that run then has 73%), 400 more
       questions for those, training again; its proposal says what is good enough for step 3.
    3. **Into the app:** Ollama template with tools; the app's ModelEval with `CHAT_MODEL=dndllm`.
7. ~~**Readable MLflow charts**~~ done (in change `stage2-domain-training`): MLflow also gets a
   `readable/` group of curves that leave out the first ~500 steps (loss smoothed over ~100
   steps, and the held-out scores).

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

### Phase 8: Mixture-of-experts variant

Our model as an MoE: each layer has several smaller expert blocks and a router that sends each
token through one or two of them. Total parameters decide how much it can store, active
parameters decide the training speed, so it should hold more exact facts (dice, AC, HP, ranges)
for the same GPU time. Still trained from scratch, in the Qwen3 MoE layout (`qwen3moe`), which
Ollama runs. Added 2026-12-12.

- Size that fits the 8 GB GPU: ~300–400M total, ~100M active. Larger (~1–2B total, ~150M
  active) only with the optimizer state in system RAM, which is slower. A 16 GB (~8B) model
  cannot be trained here: about 130 GB of training state and far more text than we have.
- To reach the larger size, try: 8-bit optimizer state (~16 → ~10 bytes per parameter of training
  state; a ~1B MoE then needs ~10 GB, split between GPU and RAM), and FP8 maths on the RTX 5070
  (faster, but saves little memory). Training fully in 4–8 bits does not work: small weight
  updates round to zero, so a high-precision copy of the weights stays. Quantizing to 4–8 bits
  is for running the finished model (GGUF for Ollama), not for training.
- RAM: Windows has 64 GB, WSL sees 47 GB. Before the larger size, raise `memory=` in Windows'
  `.wslconfig` (to ~55 GB) so the offloaded optimizer state fits. Even then an 8B model is out:
  it would fit in memory with offloading, but would take months to years and needs far more text
  than our 2.64B tokens.
- New parts: the router, a load-balancing loss so tokens do not all go to one expert, and the
  expert layers in the Ollama export.
- Same stages (pretrain, domain, Q&A) and the same data; check that 2.64B tokens is enough
  text for the experts.

**Done when:** the MoE model is compared with the dense Phase 7 model on the Phase 6 scorecard,
especially the exact-number questions, at the same or lower GPU time.

### Phase 10: Fine-tuning comparison

A yardstick, not a replacement: our own models stay trained from scratch. Take one or more
existing open models (no fixed choice; candidates include Qwen3 and Mistral / Ministral, ~1–8B,
whatever fits) and fine-tune each on our domain text and Q&A pairs, to see how far our
from-scratch models are from what a model pretrained on trillions of tokens reaches. Added
2026-12-12.

- Fits the 8 GB GPU with LoRA / QLoRA: the base model frozen (in 4 bits for QLoRA), only small
  added weights trained.
- Same data, same Phase 6 scorecard, same Ollama import, so the numbers are comparable.
- Stretch try: Qwen4-35B-A3B (35B MoE, 3B active), the same model as the Q&A judge candidate
  above. A user-shared post (2026-12-12) runs it with its full 1M-token context on one RTX 3060
  (12 GB VRAM, 16 GB RAM), expert layers in system RAM. That claim is about running it, not
  training it. Our RTX 5070 Laptop has less VRAM (8 vs 12 GB) but is a newer, faster GPU, and we
  have 64 GB RAM against 16. With the experts in RAM and a short context (a few thousand tokens
  is enough for fine-tuning), the GPU only holds attention, the context and the LoRA weights, so
  8 GB is likely enough. To check: QLoRA on a 35B MoE with offloaded experts works with our
  tools at all, and how slow it is (RAM and CPU speed matter most there).
- Ministral writes our Q&A pairs, so a fine-tuned Ministral learns partly from its own answers:
  keep that in mind when comparing it with the others.

**Done when:** each fine-tuned model has a Phase 6 scorecard next to our dense and MoE models.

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

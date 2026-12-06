# Proposal

## Why

Pretraining on the books teaches the model what the games say. It does not teach it to answer a
question. Instruction tuning (Phase 4 of the roadmap) needs question-and-answer pairs tied to the
books, tagged with system and edition so rules never mix. It also needs a separate set of test
questions about facts the model has read but never been drilled on (the quiz from decision 5).
This is the last Phase 1 change: after it, the data the later phases need is on disk.

## What Changes

- **A new command group, `dndllm qa`,** reads the D&D documents (`data/dnd/`) and the Cosmere
  documents (`data/cosmere/`) and writes pairs to git-ignored `data/qa/`. Settings live in
  `configs/qa.yaml`.
- **Template pairs for D&D stat facts:**
  - One pair per filled structured field of an entity: Monster (CR, AC, HP, size, type,
    alignment, speed, ability scores), Spell (level, school, casting time, range, components,
    duration, ritual, concentration, classes), and the fields of Magic Item, God, Race, Weapon,
    Armor, Feat, Background, Item and Trap. Fields are read from the canonical entity files
    (read-only).
  - Answers are full sentences with several wordings per field, chosen by seed.
  - A template pair is kept only if its value appears in the document text.
  - These pairs are tagged `style: stat`.
- **Model-written pairs for everything else,** D&D and Cosmere alike:
  - The local model (`ministral-3-text:8b` in the PCC Ollama, address and model in config) writes
    one pair per about 150 tokens of document, at least 1 and at most 6.
  - It returns each answer with the sentence it took the answer from, copied word for word.
  - A pair is kept only if that sentence is in the document and every number, dice expression and
    capitalised name in the answer appears in the document (decision 6, revised: quote-backed
    check). Dropped pairs are counted by reason.
  - These pairs are tagged `style: explain`.
- **Hold-outs are respected:** validation documents get no pairs. Quiz documents get pairs, but in
  a separate test file that is never used for training.
- **Every pair carries** its question, answer, supporting quote, source document id, system,
  edition, setting, book, origin (`template` or `llm`) and style. How these reach the prompt is
  decided in instruction tuning.
- **Generation is resumable:** each document's model output is cached, keyed by the document text,
  the prompt version and the model name. A stopped run continues where it stopped, and an unchanged
  document is never sent to the model twice.
- **A pilot comes first:** `dndllm qa pilot` runs about 50 documents across both systems, writes
  them out for reading and measures generation speed, before the full run of about 39k model pairs.
- **A report** gives pairs per system, book, origin, style and set, plus drop reasons and speed.

## Capabilities

### New Capabilities

- `qa-pairs`: building tagged question-and-answer pairs from the training documents, with
  templates for stat facts, checked model-written pairs for the rest, and test-only pairs for the
  quiz set.

### Modified Capabilities

None. The D&D and Cosmere documents are read, not changed.

## Impact

- **New code:** a `dndllm/qa/` package (templates, Ollama client, quote check, cache, build,
  report) and the `qa` CLI commands. The client talks to Ollama with the standard library
  (`urllib`), so there is no new dependency.
- **New config:** `configs/qa.yaml`.
- **Runtime:** the full run takes the GPU for roughly a day, so it can't overlap with training. It
  needs a working address for the PCC Ollama: `http://ollama.pcc.localhost` answered "Bad Gateway"
  on 2026-12-06 while the container was up.
- **Data stays local:** book text goes only to the local Ollama, never to a cloud API, and
  `data/qa/` is git-ignored.

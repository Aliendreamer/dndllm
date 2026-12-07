# Proposal

## Why

Q&A generation reads only the D&D canonical documents and the Cosmere documents. The 5etools
documents built in `5etools-documents` (19,466 training and quiz documents) get no pairs, so
instruction tuning would never teach the model to answer about them. 83% of them are adventure
text: places, people and plots written for the game master. The user wants the model to give
facts about adventures. Proposing actions for building adventures is a later change, because
invented answers cannot be checked against the source and need the judge experiment on the
roadmap first. The full Q&A run has not happened yet, so adding the new documents now costs one
run, not two.

## What Changes

- `configs/qa.yaml` gains `fivetools_config`, a third document input next to D&D and Cosmere.
  The 5etools training and quiz documents are read after D&D and Cosmere, and validation documents
  get no pairs, as now. 5etools has no entity fields, so it gets only model-written pairs.
- A second model prompt for **adventure documents** (`book_kind` adventure, in any system). It has
  its own prompt version, so the stored replies for other documents stay valid. It is given the
  adventure's exact title, which every question must contain, and it asks for four
  game-master question shapes: plain, location, situation and running it. Other documents,
  including the 5etools books, keep the current prompt unchanged.
- A new check: an adventure pair whose question does not contain the adventure's title is dropped
  and counted.
- Pair records gain a `book_kind` column.
- `dndllm qa pilot --source dnd_5etools` samples only the 5etools documents (3/5 adventures, 2/5
  books), so the user can read the new prompt's pairs before any full run.
- The number of pairs stays one per ~150 tokens, min 1, max 6. For 5etools that is about 46k pairs
  and about 26 GPU hours, in resumable pieces. The full run needs the user's go-ahead.

Out of scope: pairs that propose actions for building adventures; a judge pass; a general list of
document inputs (the shared-code cleanup on the roadmap).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `qa-pairs`:
  - Sources and settings: a third input (the 5etools documents).
  - Model-written pairs: covers every training and quiz document of all three inputs.
  - Question shapes: adventure documents get their own shapes and shares.
  - Quote-backed check: adds the adventure-title check.
  - Pair records: add `book_kind`.
  - Pilot run: can sample one source.
  - Build report: pairs per book kind.

## Impact

- **Code:** `dndllm/qa/` (config, sources, prompt, build, check, pilot, report) and the
  `qa pilot` CLI options. The document builds are unchanged.
- **Config:** `configs/qa.yaml` gains `fivetools_config: configs/5etools.yaml`.
- **Cache:** the stored pilot replies for non-adventure documents stay valid. Cosmere adventure
  documents in the old pilot sample are asked again under the new prompt.
- **GPU:** about 26 hours more for the full run, on the local model only; book text never leaves
  the machine.
- **Output:** `data/qa/` (git-ignored) gets one more column. No full run exists yet, so nothing
  needs migrating.

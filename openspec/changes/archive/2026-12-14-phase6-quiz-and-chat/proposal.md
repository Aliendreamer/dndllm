# Proposal

## Why

Phase 5 is done: the stage 3 model answers questions in a chat format. Phase 6 is "we have a
scorecard and can talk to the model". The scorecard is how the user chooses between models and
checkpoints, the way they already use the DndMcpAICsharpFun questions to choose a chat model and
tune its persona; so it must be repeatable, comparable across checkpoints and runs, and use the same
"passed" rule as that project. Talking to the model should use a ready-made chat (Ollama), not one of
our own.

## What Changes

- **Quiz pairs:** template pairs carry the facts an answer must contain (`expected`); `qa partial`
  also writes the quiz documents' template pairs to `quiz-partial.parquet` (never trained on).
- **`dndllm quiz <checkpoint>`:** asks the checkpoint, with our own code, three kinds of questions
  and writes a scorecard:
  1. our quiz: the template pairs of quiz documents, passed when the answer holds the expected facts;
     scored per system/edition and per question type;
  2. the DndMcpAICsharpFun questions (`reference` and `crosscheck`, read in place, read-only), passed
     by the same rule as that project's `FactMatcher`; per set and category;
  3. spot-checks for made-up rules: a fixed list of questions about things that do not exist, shown
     with the answers for the user to read (not scored).
  The scorecard goes to a report file next to the checkpoint's run and to MLflow, one MLflow run per
  scored checkpoint, so checkpoints can be compared side by side.
- **Chat in Ollama:** `dndllm model ollama-load <checkpoint>` exports the checkpoint and loads it into
  Ollama under a name, with the chat template, stop marker and a default system line, so
  `ollama run <name>` (or any Ollama UI) chats with it.

## Capabilities

### New Capabilities
- `model-quiz`: the scorecard of a checkpoint.

### Modified Capabilities
- `qa-pairs`: template pairs carry their expected facts; partial quiz pairs.
- `language-model`: load a checkpoint into Ollama for chat.

## Impact

- New `dndllm/quiz/` package and `configs/quiz.yaml`; `dndllm/qa/build.py`, `templates.py`;
  `dndllm/model/export.py`, `ollama_check.py`; `dndllm/cli.py`; tests; README, ROADMAP.
- Reads `../DndMcpAICsharpFun/Tools/ModelEval/cases/{reference,crosscheck}.json` read-only.
- GPU: a full quiz is roughly 10 minutes; the user starts it. Ollama gets a lasting model (a local
  copy of the weights on the PCC Ollama, which the user asked for).
- `pairs-partial.parquet` is rewritten with the new column (same pairs; the training run identity
  hashes the file, so `runs/instruct/` can no longer be continued, only rerun).

# Proposal

## Why

Stages 1 and 2 of the proving run (Phase 5) are done: the stage 2 model
(`runs/domain-short/checkpoints/step-000001000.pt`) has read D&D and Cosmere text, but it only
continues text; it does not answer questions. Stage 3, instruction tuning on question-and-answer
pairs, is the last stage of Phase 5, whose goal is a model that answers simple D&D questions
coherently. The full Q&A build (about 2 days of GPU) has not run, so `pairs.parquet` does not exist
yet; but about 58,000 template pairs (D&D stat facts) need no model, and the pilot left a few
hundred model-written pairs in the reply cache. Building stage 3 now, and trying it on those pairs,
proves the whole path before the long Q&A run.

## What Changes

- **Partial pairs**: a new `dndllm qa partial` command writes the training pairs available today,
  without asking the model: template pairs for every training document, and model pairs for the
  documents whose reply is already stored. It writes its own file (`data/qa/pairs-partial.parquet`)
  and never `pairs.parquet` or `quiz.parquet`, so it cannot be mistaken for the full build. Quiz
  documents give no pairs here.
- **Instruction tuning in the trainer**: a training config can name a pairs file and its share of
  the training windows. Each pair becomes one conversation in the chat format our tokenizer already
  has (`<|im_start|>` / `<|im_end|>`): a system line naming the game system and edition, the
  question, the answer. Conversations are packed into the model's context windows, and only the
  answer tokens (and the closing marker) count in the loss. The rest of each step is ordinary
  general and game text, as in stages 1–2, so the model keeps its English and game text.
- Stop-and-continue, `init_from`, checkpoints, the run log and MLflow work as in stages 1–2. The
  pairs file is part of the run's identity: continuing with a changed pairs file is refused.
- **Held-out pairs**: the pairs of a fixed, seeded slice of the training documents are left out of
  training and scored (answer tokens only) at every validation, beside the held-out text scores.
  The quiz pairs stay untouched for the Phase 6 scorecard.
- **Answer samples**: at every validation the model answers configured questions in the chat
  format, so its answers can be read in the console and MLflow.
- New config `configs/train/instruct.yaml`: from the stage 2 model, on the partial pairs (about 80%
  of the windows) and text (about 20%), a few passes over the pairs, minutes to well under an hour.
- README: how to write the partial pairs and run stage 3, and how to read its results.

Out of scope: the full Q&A run and the Q&A judge; exporting a trained model to Ollama with a chat
template and a terminal chat (Phase 6); the D&D quiz scorecard (Phase 6); changes to the template
pairs themselves.

## Capabilities

### New Capabilities
- `instruction-tuning`: training a model on question-and-answer pairs in the chat format, mixed
  with text, with answer-only loss, held-out pairs and answer samples.

### Modified Capabilities
- `qa-pairs`: a command writes the pairs available without the model (templates and stored
  replies) to a separate partial file.

## Impact

- `dndllm/qa/` (partial pairs command), `dndllm/training/config.py` (pairs settings),
  `dndllm/training/data.py` (conversations, packing, loss masks), `dndllm/training/loop.py`
  (masked loss, held-out pairs, answer samples, identity), `dndllm/training/tracking.py` (pair
  scores), `dndllm/cli.py`; tests with tiny configs.
- New `configs/train/instruct.yaml`; README; ROADMAP once it has run.
- `data/qa/pairs-partial.parquet` falls under the existing `data/qa/**` git-crypt rule.
- Running stage 3 is a short GPU job, started by the user after review. A later run on the full
  pairs needs only a config change.

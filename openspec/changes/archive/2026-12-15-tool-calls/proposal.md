# Proposal: tool calls and answering from results

## Why

The goal (ROADMAP item 10) is for our model to replace Ministral as the chat model of the
DndMcpAICsharpFun app: it chooses the app's tools itself, reads what they return and answers from
that. Today it has never seen a tool, a tool result or the app's persona. This is step 2 of three:
long context (done, `runs/long/`), then this, then the model inside the app (step 3).

The model learns the job from Ministral doing it: our own questions (never the app's 124 eval
questions) go through the app's real chat path, a recording relay between the app and Ollama saves
exactly what Ministral received and wrote, and the conversations Ministral got right become
training data.

## What Changes

- **Recording relay:** `dndllm toolchat relay` passes every request between the app and Ollama
  through unchanged and saves each chat call (request and assembled reply). It runs only while
  recording; the app is pointed at it by a compose override kept in this repo. No code in the app
  changes.
- **Questions:** `dndllm toolchat questions` writes 500 questions of ours, in batches of 50, in the
  app's eval case format: template facts from our training documents, each field asked in several
  hand-written wordings (plain and player-style, some naming the edition), plus about 5% questions
  about made-up names that should get "not in the books".
- **Recording run:** `scripts/toolchat-record.sh` sends the batches through the app's eval tool
  (full mode, as the app's `run-full.sh` does), skipping batches already recorded, so it can stop
  and resume. Ministral's answers are scored pass/fail by the app's own rule.
- **Conversations:** `dndllm toolchat build` joins the recordings with the eval reports, keeps the
  conversations Ministral passed, renders them in the Qwen3 tool format (`<tool_call>`,
  `<tool_response>`), drops those longer than 8,192 tokens, holds out 10% of the questions, and
  writes `data/toolchat/conversations.parquet`.
- **Training:** a config may name a conversations file and its share next to the pairs file. Only
  what the model writes counts in the loss: its tool calls and its answers. Starting from the
  long-context model, mixed with template pairs and text.
- **Check without the app:** on held-out conversations, does the model call the same tool as
  Ministral with valid arguments, and, given Ministral's tool results, does its answer hold the
  facts? Shown at each validation and by `dndllm toolchat check <checkpoint>`.

## Capabilities

### New Capabilities
- `tool-chat`: recording the app's conversations, the question batches, building training
  conversations in the tool format, and the held-out tool check.

### Modified Capabilities
- `instruction-tuning`: the training config's chat inputs: a conversations file and its share next
  to the pairs file, and loss counted on every assistant turn of a conversation.

## Impact

- New: `dndllm/toolchat/` (relay, questions, build, render, check), `scripts/toolchat-record.sh`,
  `configs/toolchat/` (questions settings, compose override), `configs/train/toolchat.yaml`, tests.
- Changed: `dndllm/training/config.py`, `pairs.py`, `loop.py`, `samples.py`, `tracking.py`, `cli.py`;
  `.gitattributes` gets `data/toolchat/**` (book text in tool results and reports).
- DndMcpAICsharpFun: read only. Its eval tool is built and run as its own `run-full.sh` does; its
  case files are never read for this; only the app container restarts with the override while
  recording.
- GPU: recording about 5 hours of Ministral (the user starts it, in batches); training about
  30–60 minutes; checks a few minutes.

## Not in this change

- The Ollama template with tools and the app's eval with `CHAT_MODEL=dndllm` (step 3).
- Rules and lore questions without known facts; conversations we build ourselves by rule from the
  app's tool server (a later lever if 500 turn out thin); multi-turn user dialogue; web search.

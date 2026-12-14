# Proposal

## Why

The end goal is to use our model in the DndMcpAICsharpFun app instead of Ministral: the model
chooses the app's tools, reads what they return and answers from it. The app gives the chat model
8,192 tokens (persona, tools, history, tool results, answer); five long search results fill 4,096
alone. Our model reads 2,048 tokens at most and its rotary position base (10,000) is tuned for that.
Before the model can learn tool calls (the next change, trained on conversations recorded from the
app with Ministral), it must read 8,192 tokens.

This is step 1 of 3: long context, then tool calls and answering from results, then the model in the
app scored by its ModelEval questions.

## What Changes

- **Rotary base in the model config:** `rope_theta` becomes a model config field (default 10,000, so
  today's configs and checkpoints keep working). The model, the GGUF export and Ollama use it.
- **Longer model from a shorter one:** a run may start from a checkpoint whose model differs only in
  context length and rotary base: weights only depend on vocabulary, layers, width, heads and
  feed-forward width. Another shape or tokenizer is still refused.
- **Proof the long context works,** at every validation of a run whose context is over 2,048:
  - the held-out text scores per quarter of the window (do later positions do as well as earlier?);
  - the held-out scores at 2,048 tokens, the length the model had before (nothing lost);
  - a "find the number" test: a number planted at several depths of a long passage; passed when the
    model repeats it at the end.
- **`configs/model/small-8k.yaml`** (8,192 tokens, base 500,000) and **`configs/train/long.yaml`**:
  continue the stage 2 model (`runs/domain-short/checkpoints/step-000001000.pt`) for about 100M
  tokens, mostly long English books, little game text (it was read 3 times already); about 2 hours.

## Capabilities

### New Capabilities

- `long-context`: checking a long-context run: scores per quarter of the window, at the old length,
  and the find-the-number test.

### Modified Capabilities

- `language-model`: the model config gains the rotary base; the export writes it.
- `pretraining`: starting from a checkpoint allows another context length and rotary base.

## Impact

- Code: `dndllm/model/config.py`, `qwen3.py`, `export.py`; `dndllm/training/checkpoints.py`,
  `loop.py` (validation); a small module for the long-context checks; configs; tests.
- GPU: one run of about 2 hours (started by the user). Memory at 8,192 tokens with batch 1 is
  measured first; if it does not fit, recomputing activations is added as a training option.
- Stage 3 (`runs/instruct`) is not redone here: the next change trains tool calls on the long model.
- Nothing changes in DndMcpAICsharpFun.

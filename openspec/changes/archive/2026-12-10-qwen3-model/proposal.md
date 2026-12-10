# Proposal

## Why

Phase 3 trains our own model, and that model must run in Ollama. If its layout, weights file or
tokenizer were wrong in a way that only shows on import, we would find out after days of GPU
time. So the model comes first, with proof that Ollama runs it the way our code does.

## What Changes

- Our own Qwen3-layout model in plain PyTorch, sized by a YAML config. The proving-run size is
  124.3M parameters: 14 layers, width 768, 12 heads, 2,048 tokens of context.
- Export of a model and our tokenizer to a GGUF file, the format Ollama reads.
- `dndllm model ollama-check --url <address>`: trains a tiny model for a minute, imports it into
  Ollama under a test name, compares tokens and output with our own code, and deletes it.

Out of scope: the training loop, checkpoints and data loading (the next change); fast generation
(the chat, Phase 6); chat templates (instruction tuning, Phase 5).

## Capabilities

### New Capabilities

- `language-model`: the model, its config, and its export to Ollama.

### Modified Capabilities

None.

## Impact

- **Code:** new package `dndllm/model/`, a `model` command in `dndllm/cli.py`, and
  `configs/model/small.yaml`.
- **Dependencies:** `gguf` (writes the file); `transformers` for development only (the reference
  the tests compare with).
- **Ollama:** the check adds a test model of a few MB named `dndllm-test` and deletes it. It is
  trained on the bundled public-domain text, never on book text.

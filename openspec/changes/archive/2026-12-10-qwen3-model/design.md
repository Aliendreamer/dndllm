# Design

## Context

See the proposal. The layout (Qwen3) was chosen on 2026-12-05 and the context length on
2026-12-10 (Serena memories `decisions/tech-stack` and `decisions/phase-3-model`).

## Goals / Non-Goals

**Goals:** our own model that matches the Qwen3 reference, and proof that Ollama runs it.

**Non-Goals:** see "Out of scope" in the proposal.

## Decisions

**D1. Parameter names are Hugging Face's Qwen3 names** (`model.layers.0.self_attn.q_proj.weight`,
…). The reference test then loads our weights with no renaming, so a mismatch cannot hide in a
mapping of our own.

**D2. Full attention heads and shared word tables.** Every head has its own keys and values:
sharing them saves memory only when generating, and this model is small. The input and output
tables are one tensor, which saves 25M of 149M parameters.

**D3. We write the GGUF file ourselves with the `gguf` package.** The alternative, llama.cpp's
converter script, needs a copy of llama.cpp, a Hugging Face model folder, and a patch to recognize
our tokenizer. Ours is one name table and a list of settings. The tokenizer is declared as
`qwen2`, whose split rule ours copies.

**D4. The check trains a tiny model instead of using random weights.** A random model with shared
word tables mostly repeats its last token, so it would agree with a broken import. A model that has
memorized some text depends on all of its input, and picks its next token with a clear margin, so
small rounding differences in Ollama do not matter.

**D5. The check compares the reply text and token ids.** Ollama's ids come from tokenizing prompt
and reply again, so they are not always the ids it generated (found in the first real run: "." and
a newline came back as one token). So the reply is compared as text, and Ollama's ids with our own
tokenization of the same text.

**D6. The address is a required option.** The container's address changes when it is recreated.

## Risks / Trade-offs

- Ollama does not normalize text to NFC as our tokenizer does, so a decomposed accent would give
  other tokens there. Keyboards type composed letters, so this is accepted.
- The check would replace a model already named `dndllm-test` → it refuses if one exists.

# Phase 3 (Model and training loop) decisions

Decided one by one with the user. Revisions get a dated "Revised" note; originals are kept.
Base choices from `mem:decisions/tech-stack` #1 (plain PyTorch), #7 (must import into Ollama),
#8 (Qwen3 layout with QK-norm).

Split into two OpenSpec changes: the model with the Ollama round-trip first, then the training loop.

## 1. Context length — decided 2026-12-10: B (2,048 tokens)
Share of documents over 1,024 / 2,048 tokens: D&D 2.0% / 0.4%, 5etools 3.5% / 0.3%,
Cosmere 4.5% / 0.3%, FineWeb-Edu 27.7% / 9.2% (first shard).
- A. 1,024. + fastest; holds over 95% of game documents whole. − cramped chat, little room to
  paste in rules text.
- **B. 2,048** ← chosen. + nearly every game document whole; room for a conversation or rules text
  from the D&D app. − estimated 10–15% slower training (same memory: half as many slices per step).
- C. 4,096. + longer chats. − estimated 30–45% slower; almost no game text is that long.
- Why B: raising it later means more training, and the model will run in Ollama next to the D&D app.

## Model outcome (2026-12-10; change archived as 2026-12-10-qwen3-model)
- `dndllm/model/`, 124.3M parameters (14 layers × 768, 12 heads, feed-forward 2,048, shared word
  tables). Output equals Hugging Face's Qwen3 with the same weights.
- `dndllm model ollama-check --url …` passed against PCC Ollama 0.40.19. The GGUF file is written
  with the `gguf` package, not llama.cpp's converter.
- Why Qwen3 (the user asked again): Ollama only runs layouts it knows; we use the blueprint, not
  its weights.
- Not tested yet: the full model on the GPU.

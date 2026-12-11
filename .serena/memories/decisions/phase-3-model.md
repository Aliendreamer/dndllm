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

## 2. Game text in stage 1 (general pretraining) — decided 2026-12-10: B (2%)
Train tokens: general 2.61B, game text 13.7M (0.5%).
- A. None. + simplest, one job per stage. − game names first met in stage 2.
- **B. 2%** ← chosen: each game text is read about 4 times in stage 1. + game words learned from
  the start, game scores watchable throughout. − uses some of the safe repeats.
- C. 10% (about 18 readings). + strongest game flavor early. − high memorization risk.
- Why B: about four readings is where published research finds repeats still nearly as useful as
  new text. One number in the config.

## Training loop outcome (2026-12-11)
- `dndllm train --config configs/train/pretrain.yaml`. Stopped-and-continued equals uninterrupted
  exactly on the GPU (losses and weights). About 25,500 tokens/s, so about 27 h for 2.5B tokens.
- PyTorch deterministic mode is on: Flash Attention's default backward pass is not repeatable. It
  seems to cost about 10% speed; kept because a resume can then be checked exactly.
- Batch 2 × 16 (about 5 GB): batch 4 is ~5% faster but needs 6.2 GB, and other programs use up to 3.

# Phase 2 (Tokenizer) decisions

Decided one by one with the user. Revisions get a dated "Revised" note; originals are kept.
Base choices from `mem:decisions/tech-stack` #2 (HF `tokenizers` byte-level BPE, ~32k vocab,
digit splitting) and #5 (uint16 memmap shards).

## Context (measured 2026-12-06)
General corpus ~3B tokens (FineWeb-Edu 2.1B, Cosmopedia 0.6B, Gutenberg 0.3B); D&D ~4.4M,
Cosmere ~1.6M → domain is ~0.2% of all text. Q&A: only the pilot exists.

## 1. Domain share of the tokenizer's training sample — decided 2026-12-06: B
- A. Natural mix (~0.2%). + best general-English compression. − names like Roshar, spren,
  Tiamat split into 3–4 pieces: wastes context, harder for the model to learn.
- **B. Moderate boost (~10%)** ← chosen: domain text repeated in the tokenizer sample.
  + domain names get whole tokens; general cost tiny at 32k vocab. − slightly worse general
  compression.
- C. Heavy boost (~25%). + most domain coverage. − noticeable general-text cost.
- Why B: the model exists for the domain; confirmed by measurement — train A/B/C (minutes on
  ~1 GB sample), compare tokens per word on general and D&D/Cosmere validation sets and how ~20
  test names split, keep the winner. Weight is a config value.

## Calls stated to the user (not objected)
- Pre-tokenizer = Qwen2's split regex verbatim (it already splits each digit), so llama.cpp's
  runtime pre-tokenizer matches ours and it fits the Qwen3 layout; the GGUF converter needs a
  one-line hash registration for our vocab.
- Reserve Qwen3 chat tokens now: `<|endoftext|>`, `<|im_start|>`, `<|im_end|>`.
- Phase 2 tokenizes book + corpus text; Q&A tokenization waits for instruction tuning (format
  depends on the chat template).

Revised 2026-12-06 (measured, `tokenizer report` at 1e8 chars, table in the change's notes.md):
user confirmed **0.10** after also comparing 0.15. 0→0.10: D&D −7.6%, Cosmere −8.3% tokens/word,
general +0.3%; nearly all test names become one token. 0.10→0.15: domain −1%, general +0.1–0.3%,
identical term splits. 0.25 rejected: +2% domain for repeating the book text ~10x.
Report terms are measured mid-sentence (" Roshar"): that is how names appear in running text.

## Outcome (measured 2026-12-06; change archived as 2026-12-06-phase-2-tokenizer)
- Tokenizer: vocab 32,768, weight 0.10, 1e9-char sample; trained in 1m54s, 6.1 GB peak;
  fingerprint `ca1df91d982467ff…` (full value in `data/tokenizer/meta.json`).
- Token files: **2.63B tokens**, 5.0 GB in `data/tokens/` (uint16 `.bin` + `index.json` per
  source). Train tokens: FineWeb-Edu 1.87B, Cosmopedia 454M, Gutenberg 289M, D&D 4.2M,
  Cosmere 1.5M → domain is ~0.2% of training tokens.
- **Consequence for Phase 3:** the training data loader must up-weight D&D/Cosmere (sample them
  far above their natural share), otherwise the model barely sees the domain.
- `--retokenize` wipes a source's files on every run; resume an interrupted one with a plain
  `tokens build`. A file listed as done but missing or short is redone automatically.

# Proposal

## Why

Phase 1 left all training text on disk: about 3B tokens of general English and about 6M tokens of
D&D and Cosmere. The model cannot read text. It reads token IDs, so it needs a tokenizer of
our own, trained once and kept for life (changing it later means re-tokenizing everything and
retraining every model). Training also needs the text pre-converted to token files, so the GPU
never waits on tokenization and a multi-day run can resume at an exact position.

## What Changes

- A **tokenizer trainer**: byte-level BPE, vocabulary 32,768. It learns from a fixed-seed sample
  of about 1 GB of text: the general sources at their 70/20/10 mix, plus D&D and Cosmere text
  boosted to about **10%** of the sample (decision B, Phase 2 memory). Validation documents are
  never in the sample.
- **Ollama-compatible splitting**: text is split into words with Qwen2's rule unchanged.
  That rule already puts every digit in its own piece ("1d8" → `1` `d` `8`), and llama.cpp
  implements it too, so our tokenizer behaves the same once exported to GGUF.
- **Reserved chat markers** `<|endoftext|>`, `<|im_start|>`, `<|im_end|>`, each always one token,
  so instruction tuning never changes the vocabulary.
- A **tokenizer report** that compares domain weights (0 / 0.10 / 0.25 by default): tokens per word
  on each validation set and how a list of test names and dice notation split. The user reads it
  and picks the weight to keep.
- A **tokenize step** that turns every training and validation document into token IDs, each
  document ended by `<|endoftext|>`, and stores them as uint16 token files, **one set per
  source** (FineWeb-Edu, Cosmopedia, Gutenberg, D&D, Cosmere). The training mix is then a
  training-time choice.
- Each set of token files records the **fingerprint of the tokenizer** that made it. Token files
  from a different tokenizer are refused instead of silently used.
- The tokenize step is **resumable**: an interrupted run continues file by file and never counts
  a half-written file.
- CLI commands: `dndllm tokenizer train`, `dndllm tokenizer report`, `dndllm tokens build`, and a
  status view.

Out of scope:
- Q&A pairs. They are tokenized with instruction tuning (Phase 5), since their layout depends on
  the chat template.
- The training loop and the reader that mixes sources during training (Phase 3).
- GGUF export itself (later). This change only keeps the tokenizer exportable.

## Capabilities

### New Capabilities

- `tokenizer`: training our tokenizer from the corpus and book text, its splitting rules and
  reserved tokens, its saved files and fingerprint, and the report that compares domain weights.
- `token-shards`: converting documents into per-source uint16 token files with an index,
  validation kept apart, resumable writing, and refusing files made by another tokenizer.

### Modified Capabilities

None. `project-tooling` already covers offline CPU tests and git-ignored outputs; the
`general-corpus`, `dnd-documents` and `cosmere-documents` outputs are read, not changed.

## Impact

- New package code under `dndllm/tokenizer/` and `dndllm/tokens/`, new CLI commands, and a new
  `configs/tokenizer.yaml`.
- New dependency: `tokenizers` (Hugging Face, Rust, parallel). No `datasets`: plain parquet
  reading with `pyarrow` is enough.
- Disk: tokenizer files of a few MB; token files about 2 bytes per token, about **6 GB** for the
  3B stage, all under git-ignored `data/`.
- Time: tokenizer training takes minutes on the CPU; the full tokenize run is estimated at 30–60
  minutes on 12 threads. No GPU use. The full run is started only after asking the user.

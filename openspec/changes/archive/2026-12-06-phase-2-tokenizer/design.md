# Design

## Context

- See proposal.md (Why) and the specs `tokenizer` and `token-shards`. Decisions behind this
  change: Serena memories `decisions/tech-stack` (#2 tokenizer, #5 memmap shards, #8 Qwen3 layout)
  and `decisions/phase-2-tokenizer` (#1 domain weight B).
- Inputs on disk, measured 2026-12-06:
  - `data/corpus/<source>/{train,val}-NNNNN.parquet` (columns `id, source, text, est_tokens,
    sha1`), about 100M estimated tokens per train shard: FineWeb-Edu 21 train shards (2.1B),
    Cosmopedia 6 (0.6B), Gutenberg 3 (0.3B), one val shard each (~5M).
  - `data/dnd/documents.parquet` (14,835 docs, `holdout` = train | quiz) and
    `data/dnd/validation.parquet` (305 docs); `data/cosmere/` the same (4,357 docs, 86 val).
    Domain text ≈ 24M characters ≈ 6M tokens.
- Existing helpers to reuse: `config_util` (YAML + validation, `ConfigError` naming the field),
  `io.write_atomic` / `write_json`, the CLI pattern (lazy imports, `_fail` one-line errors).

## Goals / Non-Goals

**Goals:**

- A tokenizer that compresses English and RPG text well and that llama.cpp can reproduce exactly.
- Token files the Phase 3 loader can memory-map directly, with a guard against stale tokens.

**Non-Goals:**

- No training-time mixing, sequence packing or random access by document (Phase 3 reads the flat
  streams and cuts windows itself).
- No GGUF conversion now. Only the files and settings the converter needs.
- No Q&A tokenization (chat template belongs to Phase 5).

## Decisions

### D1. Library and model: HF `tokenizers` byte-level BPE, vocabulary 32,768

Per tech-stack #2. 32,768 = 2^15 (a multiple of 64, which suits GPU matrix sizes) fits uint16
with room to spare. Alternatives (SentencePiece, reusing GPT-2/Llama-3) were rejected there.

### D2. Pipeline: NFC → Qwen2 split → ByteLevel, ByteLevel decoder

- Normalizer `NFC`, as Qwen2/Qwen3 do.
- Pre-tokenizer: `Split` with Qwen2's regex, behavior `isolated`, then `ByteLevel(add_prefix_space=
  False, use_regex=False)`. The regex has `\p{N}` as its own alternative, so every digit stands
  alone.
- Decoder `ByteLevel`; no post-processor (no automatic BOS/EOS, Qwen-style).
- Why: llama.cpp has its own implementation of the pre-tokenizer per named type (`qwen2`), so
  using the same regex means GGUF inference splits exactly as we trained. Our own regex would
  need a llama.cpp code change. The converter identifies the type by hashing token IDs of a
  fixed text, which differs with our vocabulary; at export we add one line mapping our hash to
  `qwen2` (noted for the export change).

### D3. Special tokens and config files

`<|endoftext|>` = 0, `<|im_start|>` = 1, `<|im_end|>` = 2, registered as special tokens before
training so BPE never merges into them. `tokenizer_config.json`: `eos_token` and `pad_token`
`<|endoftext|>`, `add_bos_token: false`, `model_max_length` left to Phase 3. Chat template is
not written now (Phase 5).

Marker strings that appear literally inside documents (web pages quoting `<|endoftext|>`)
are encoded as plain text while training and tokenizing (`encode_special_tokens`), so a document is
never cut in two and stray chat markers never enter the token files; the end marker is added by
ID. The flag is not saved, so the saved tokenizer keeps real markers for chat (found in review).

### D4. Training sample: seeded, budgeted by characters, domain repeated

- Budget in characters (config `sample_chars`, default 1.0e9). Domain part = `domain_weight ×
  budget`; general part = the rest, split by the shares (0.7 / 0.2 / 0.1).
- General documents: rows drawn from that source's **train** shards in a seeded random order
  (shard order shuffled, then row order within a shard), taken until the source's character
  budget is reached. Val shards are never opened for the sample.
- Domain documents: all D&D and Cosmere documents from `documents.parquet` (train + quiz; never
  `validation.parquet`), in their natural D&D/Cosmere ratio, cycled in a seeded order until the
  domain budget is reached (about 4 passes at weight 0.10). Repeating a document only multiplies
  its word counts in BPE, which is exactly the weighting we want.
- The sample is streamed to `train_from_iterator`; it is never written to disk. A record of the
  characters taken per source goes into the metadata.
- Alternative considered: weight by token count instead of characters. Rejected: tokens are what
  we are building; characters are known before.

### D5. Saving: temp folder, atomic rename, fingerprint

Training writes into `data/tokenizer.tmp/` and renames it to `data/tokenizer/` only when done
(an old `data/tokenizer/` is moved aside first and removed after). Files: `tokenizer.json`,
`tokenizer_config.json`, `special_tokens_map.json`, `meta.json` (fingerprint = SHA-256 of
`tokenizer.json` bytes, first 16 hex characters shown; vocab size, domain weight, seed, sample
characters per source, `tokenizers` version, time taken). Retraining over an existing tokenizer
whose fingerprint appears in any token index needs `--force`. A crash between the two renames is undone on the
next run (the moved-aside `.old` folder is put back, never deleted).

### D6. Report: one temp tokenizer per weight

`dndllm tokenizer report [--weights 0,0.1,0.25]` trains each tokenizer into a temp folder with
the same config except the weight, then measures on the validation sets (corpus val shards, D&D
and Cosmere `validation.parquet`): tokens per word (words = whitespace-split pieces) and
characters per token. Test terms come from config (`report_terms`: e.g. Roshar, spren,
Stormlight, Tiamat, Mordenkainen, Strahd, beholder, 1d8+5, DC 15, "+2 longsword"). Output is a
plain table; `--json` for machines. Each training is minutes on 12 threads, so the report takes
roughly 10–30 minutes; `--sample-chars` lets a quick look use a smaller sample.

### D7. Token files: one output file per input file

- `data/tokens/<source>/<split>-NNNNN.bin`: corpus shard `train-00003.parquet` → `train-00003.bin`;
  D&D `documents.parquet` → `train-00000.bin`, `validation.parquet` → `val-00000.bin`.
- Why one-to-one: resume and corpus extension fall out naturally (a new parquet shard → a new
  bin), and each bin's provenance is obvious. Biggest file ≈ 100M tokens = 200 MB.
- Encoding: `pyarrow` reads `text` in record batches, `Tokenizer.encode_batch` (Rust, uses all
  threads), each document's IDs + `<|endoftext|>` appended to a uint16 buffer, flushed to
  `<name>.bin.tmp`, then `os.replace`. Order = row order.
- Alternative considered: fixed-size output shards mixing input files. Rejected: harder resume,
  and corpus extension would rewrite the last shard.

### D8. Index and fingerprint guard

`data/tokens/<source>/index.json`: `tokenizer_fingerprint`, and per file `name`, `split`, `docs`,
`tokens`, `input` (path, size, modification time, SHA-1 of the input parquet bytes). Written
after each finished file (atomic). The format lives in `dndllm/tokens/index.py`, which both the
retrain guard and the builder use. On a run:
- index fingerprint ≠ current tokenizer → error naming both, unless `--retokenize` (then the
  source's folder is cleared and rebuilt);
- input listed with matching size and modification time → skipped without reading it (a rerun
  over ~5.6 GB of inputs is a few `stat` calls); if only the time changed, the SHA-1 decides;
- input listed but changed (e.g. D&D documents rebuilt) → error, `--retokenize` to redo;
- input not listed → tokenized and appended.

A small loader `open_tokens(source, split, tokenizer_dir)` returns read-only `numpy.memmap`
arrays after the same fingerprint check; Phase 3 builds on it.

### D9. CLI

`dndllm tokenizer train [--config] [--force]`, `dndllm tokenizer report [--weights] [--sample-chars]
[--json]`, `dndllm tokens build [--config] [--source …] [--retokenize]`, `dndllm tokens status [--json]`
(`tokens build|status` rather than `tokenize [status]`: same shape as `corpus build|status`). Same patterns as `corpus`: lazy imports, one-line FAIL + hint, non-zero exit.
Progress lines per finished file (source, file, docs, tokens, tokens/s).

### D10. Config: `configs/tokenizer.yaml`

`vocab_size`, `sample_chars`, `general_shares` (fineweb_edu / cosmopedia / gutenberg),
`domain_weight` (0.10), `seed`, `report_weights`, `report_terms`, input paths (corpus, dnd,
cosmere data folders) and output paths (`data/tokenizer`, `data/tokens`). Loaded into frozen
dataclasses with `config_util` validation.

## Risks / Trade-offs

- [BPE training not reproducible across runs or library versions] → pin `tokenizers` in
  `uv.lock`; test that two trainings on the same tiny input give identical `tokenizer.json`;
  the fingerprint guard catches any drift before it reaches training.
- [Training RAM on a 1 GB sample] → word counting keeps only unique words; expected a few GB of
  64 GB. If it is high, lower `sample_chars` (config).
- [Gutenberg books are huge single documents] → the character budget takes whole books, so
  Gutenberg's sample is a few hundred books; acceptable at its 10% share. `encode_batch` handles
  long texts; batch size is by characters, not rows, to keep memory flat.
- [llama.cpp hash mismatch at export] → known one-line converter change, recorded in D2; prove
  it in the export change with a tiny model.
- [Domain repetition biases merges towards book boilerplate (headers like "D&D 5e (2024) ·
  Player's Handbook")] → that is real text the model sees every document, so compact tokens for
  it are useful; the report shows any oddities.
- [Disk ≈ 6 GB for token files] → fine (600+ GB free).

## Migration Plan

New outputs only; nothing existing changes. Order to run: `dndllm tokenizer report` (user picks
weight; config updated if not 0.10) → `dndllm tokenizer train` → `dndllm tokens build` (asked before
starting the full run) → `dndllm tokens status`.

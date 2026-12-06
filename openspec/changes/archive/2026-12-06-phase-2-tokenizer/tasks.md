# Tasks

## 1. Dependency and config

- [x] 1.1 Add `tokenizers` with `uv add tokenizers`; verify `uv.lock` updates and `uv run python -c "import tokenizers"` works
- [x] 1.2 Write `configs/tokenizer.yaml` (D10: vocab 32768, sample 1.0e9 chars, shares 0.7/0.2/0.1, domain weight 0.10, seed, report weights 0/0.1/0.25, report terms, input and output paths)
- [x] 1.3 Implement the frozen config dataclasses and loader with `config_util` validation (unknown fields, vocab ≤ 65,536, shares sum to 1, domain weight 0–0.5 inclusive of 0, positive sample size); verify with tests for a valid config and each invalid field, where the error names the field

## 2. Training sample (spec: tokenizer)

- [x] 2.1 Implement the seeded sample iterator (D4): general train shards only, per-source character budgets, domain documents (train + quiz) cycled to the domain budget, never validation; verify with fixture parquet files that the domain share is within 1 point of 0.10, each general share within 1 point, weight 0 gives no domain text, no validation document appears, and two iterations with the same seed are identical
- [x] 2.2 Make missing inputs fail clearly; verify a test where a configured source folder is empty gives an error naming the source and the command that builds it

## 3. Tokenizer training and saving (spec: tokenizer)

- [x] 3.1 Build the tokenizer pipeline (D2, D3: NFC, Qwen2 split regex, ByteLevel, reserved markers 0/1/2); verify tests on a tiny trained tokenizer: digits in "Roll 1d8+15, DC 15" are single-digit tokens, emoji/accents/control characters round-trip to NFC with no unknown token, `<|im_start|>user\nHi<|im_end|>` keeps each marker as one token with its reserved ID
- [x] 3.2 Implement training + atomic save (D5: temp folder, rename, `tokenizer.json`, `tokenizer_config.json`, `special_tokens_map.json`, `meta.json` with fingerprint and sample counts); verify tests: output files complete with the listed metadata, two trainings on the same fixture data give identical `tokenizer.json`, an exception mid-training leaves no new tokenizer in the output folder, retraining over a tokenizer referenced by a token index is refused without `--force`
- [x] 3.3 Implement the comparison report (D6: one temp tokenizer per weight, tokens per word and chars per token per validation set, term splits, `--json`); verify a fixture test prints one row per weight and validation set, one row per term and weight, and the saved tokenizer's fingerprint is unchanged

## 4. Token files (spec: token-shards)

- [x] 4.1 Implement tokenizing one input parquet into a `.bin` (D7: batched `encode_batch`, `<|endoftext|>` after each document, uint16, `.tmp` + `os.replace`) and refusing a vocabulary over 65,536; verify tests that a file read back and split at `<|endoftext|>` decodes to the NFC source documents in order, and that an oversized vocabulary stops before writing
- [x] 4.2 Implement per-source runs with the index and guards (D7, D8: split mapping incl. quiz docs → train, input size + SHA-1, skip finished, append new inputs, fingerprint and changed-input errors, `--retokenize`); verify tests: splits follow the source data, quiz documents land in D&D train, a re-run rewrites nothing and reports done, a new corpus shard is appended without touching existing bins, a different tokenizer fingerprint or a changed input gives an error naming the source, `--retokenize` rebuilds
- [x] 4.3 Verify resume: inject a crash after the first file of a source, re-run, and compare with an uninterrupted run (byte-identical bins and index, orphan `.tmp` removed)
- [x] 4.4 Implement `open_tokens(source, split, tokenizer_dir)` returning read-only memmaps after the fingerprint check; verify tests that it returns the expected token counts and refuses a mismatched fingerprint

## 5. CLI, status and docs

- [x] 5.1 Add `dndllm tokenizer train|report` and `dndllm tokens build|status` (D9, lazy imports, one-line FAIL + hint, non-zero exit); verify CLI tests: help lists the commands, a bad config fails cleanly, status before tokenizing reports nothing done and exits 0, status after a fixture run shows exact docs/tokens/size per source and split, `--json` prints one object
- [x] 5.2 Add a "Tokenizer and token files" section to the README (commands, order, time and disk estimates) and new words to `cspell.json`; verify cspell passes on changed files

## 6. Gates and real runs

- [x] 6.1 Run the gates: `uv run ruff check`, `uv run ruff format --check`, `uv run pytest`; verify all green and record the counts here — ruff check clean; ruff format clean on new code (6 older test files were already unformatted, left as is); pytest 529 passed, 3 skipped (2 GPU, 1 network)
- [x] 6.2 Run `dndllm tokenizer report` on the real data; give the user the table and the term splits to pick the domain weight; update `configs/tokenizer.yaml` if the pick is not 0.10; record the table in `notes.md` — done: weights 0/0.10/0.25 and 0.10/0.15 at 1e8 chars; user kept 0.10 (notes.md)
- [x] 6.3 Run `dndllm tokenizer train` on the real data; verify `meta.json` and record time, RAM peak and fingerprint in `notes.md` — 1m54s, 6.1 GB peak, fingerprint ca1df91d982467ff (notes.md)
- [x] 6.4 After asking the user, run the full `dndllm tokens build`; verify `dndllm tokens status` shows every source and split done, the token counts are recorded in `notes.md`, and `git status` shows nothing under `data/` — done: 2.63B tokens, 15m19s resumed, 6.1 GB peak, 5.0 GB on disk (notes.md)

## Workflow follow-up

- [x] Simplify pass (4 reviews; fixes applied) and code review (1 important + 8 nits; 8 fixed, 2 left: corrupt index.json traceback, pruning removed inputs); gates re-run: ruff clean, pytest 543 passed, 3 skipped
- [x] User approval and manual check (user approved 2026-12-06)
- Archive the change (sync the `tokenizer` and `token-shards` specs) and commit
- Record the chosen weight and the measured numbers in `mem:decisions/phase-2-tokenizer`

# Tasks

## 1. Config and dependencies

- [x] 1.1 Add `huggingface_hub` and `pyarrow` as runtime dependencies and a `network` pytest marker that is skipped unless `-m network` is given; verify `uv sync` updates `uv.lock`, `uv run pytest` still passes, and a dummy `network` test reports as skipped with a reason
- [x] 1.2 Write `configs/corpus.yaml` (per design D8: target 3B, val 5M per source, shard ~100M, seed, `min_chars` 200, shares 0.7/0.2/0.1, Cosmopedia subset weights without `auto_math_text`, Gutenberg cutoff 1955 and LoCC prefixes), pinning each dataset to its current commit SHA looked up on the Hub; verify the SHAs resolve on huggingface.co
- [x] 1.3 Implement the frozen config dataclasses, the YAML loader and validation (shares sum to 1, positive targets, known sources and subsets, revision set); verify with tests for a valid config and for each invalid field, where the error names the field and no fetcher is called

## 2. Cleaning and filters

- [x] 2.1 Implement the common cleaning (NFC, strip, blank-line collapse, `min_chars`), the `est_tokens = ceil(chars/4)` rule and the SHA-1 of the cleaned text; verify with unit tests for each rule and the drop reasons
- [x] 2.2 Implement the Gutenberg filters: fiction by LoCC prefix or subjects/bookshelves, author death year ≤ cutoff with a missing year excluding the book, leftover boilerplate removal, hard-wrap joining; verify with tests on fixture metadata and text (fiction/non-fiction, dead/alive/unknown authors, multi-author books, START/END markers, wrapped paragraphs)

## 3. Builder (spec: general-corpus)

- [x] 3.1 Define the `Fetcher` seam (`list_files`, `fetch`) and a `LocalFixtureFetcher` that serves tiny parquet files generated in `tmp_path` for all three sources; verify a test lists and fetches fixture files
- [x] 3.2 Implement the plan (sorted file list shuffled by seed, Cosmopedia subsets interleaved by weight, saved to `plan.json` and reused, never re-listed); verify that two builds from the same config produce identical plans and that an existing plan is reused even if the fetcher's listing changes
- [x] 3.3 Implement the build loop: cursor over plan and rows, validation slice first then train, dedupe across val and train, shards cut by estimated tokens, atomic `.tmp` + `os.replace` for shards and `state.json`, the last shard closed at target; verify the mix within 2% of target, val/train disjointness, and that two builds into empty dirs are byte-identical
- [x] 3.4 Implement extension and refusal: a higher target appends new shards after the old ones without re-fetching processed files, and a lower target is refused; verify that a 2× extension keeps all earlier shard files and the val slice byte-identical, and that the fetcher is not called for already-processed files
- [x] 3.5 Implement resume: delete orphan `.tmp` files on start, rebuild the dedupe set from the `sha1` columns, continue from the cursor; verify by injecting a crash mid-shard, re-running, and comparing with an uninterrupted build (byte-identical)
- [x] 3.6 Implement the real `HubFetcher` (`hf_hub_download` at the pinned revision into `data/corpus/raw/<source>/`, 5 retries with backoff, `HF_TOKEN` if set, prefetch of the next file in a background thread); verify a `network`-marked test fetches one small real file (run once by hand)

## 4. CLI and status

- [x] 4.1 Add `dndllm corpus build [--config] [--source]` and `dndllm corpus status [--config] [--json]` (lazy imports like Phase 0); verify CLI tests: help lists both, status before any build reports zero progress and exits 0, status after a fixture build shows per-source train/val docs, estimated tokens (labeled as estimates), progress towards target, drops by reason and no pending work, and `--json` prints exactly one object
- [x] 4.2 Make build errors clean: a bad config, a missing revision or a network failure gives a one-line FAIL with a hint and no traceback, and a non-zero exit; verify with tests using a failing fetcher

## 5. Docs, gates and the real build

- [x] 5.1 Add dataset attribution to `NOTICE` (FineWeb-Edu ODC-By, Cosmopedia Apache-2.0, Gutenberg dataset MIT plus public-domain texts) and a "Build the general corpus" section to the README (commands, disk and time estimates, running it in your own terminal); verify cspell passes on both files
- [x] 5.2 Run the gates: `uv run ruff check` and `uv run pytest` (offline, CPU); verify both are green and record the counts — ruff clean; pytest 143 passed, 3 skipped (2 GPU, 1 network; the network test passes with `-m network`); cspell 0 issues
- [x] 5.3 Run the real 3B build (the user starts it in their own terminal, or Claude runs it outside the sandbox with approval). Watch the first shard of each source, then let it finish; verify `dndllm corpus status` shows each source at its share of 3B with no pending work, `git status` shows nothing new, and record the time taken, disk used, drop counts and real per-source sizes in the change's `notes.md`

## Workflow follow-up

- Simplify pass, then code review (developer-flow), then user approval and manual check
- Archive the change (sync the `general-corpus` spec) and commit

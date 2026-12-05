# Design

## Context

- See proposal.md (Why) and `specs/general-corpus/spec.md` (requirements). The decisions behind
  this change are in the Serena memory `decisions/phase-1-data` (decisions 1, 2, 5).
- Phase 0 left a `uv` project with a `dndllm` CLI (`gpu-check`, `smoke`), YAML + dataclasses as
  the config style (tech-stack decision 6), pytest + ruff gates, and offline CPU-only tests.
- Datasets, checked on Hugging Face on 2026-12-05:
  - `HuggingFaceFW/fineweb-edu`, config `sample-10BT`: 14 parquet files of about 2.15 GB each,
    28.5 GB total, about 10B GPT-2 tokens, 9.67M documents. Columns include `text`, `id`,
    `token_count`. License ODC-By.
  - `HuggingFaceTB/cosmopedia` (v1): subsets `stories`, `web_samples_v1`, `web_samples_v2`,
    `stanford`, `openstax`, `khanacademy`, `wikihow`, `auto_math_text`. Columns include `text`,
    `text_token_length`, `format`, `audience`. License Apache-2.0.
  - `sedthh/gutenberg_english`: 48,284 English books, 10.7 GB. Columns `TEXT`, `SOURCE`, and
    `METADATA`, a JSON string with `title`, `authors` (with dates), `subjects`, `locc` and
    `bookshelves`. Most Gutenberg boilerplate is already removed. License MIT (the dataset);
    the texts are Gutenberg eBooks.
- Need at the 3B stage (70/20/10): FineWeb-Edu ~2.1B, Cosmopedia ~0.6B, Gutenberg ~0.3B
  estimated tokens. At 7B: ~4.9B / ~1.4B / ~0.7B. All three cover both stages.

## Goals / Non-Goals

**Goals:**

- One command builds the corpus unattended for hours, survives interruption, and can be re-run
  safely at any time.
- Output that Phase 2 (tokenizer training and uint16 sharding) reads directly, document by
  document, with source and ID.

**Non-Goals:**

- No near-duplicate (fuzzy) dedupe, quality classifier or language ID. FineWeb-Edu and
  Cosmopedia are already filtered; exact dedupe is enough here.
- No splitting of long documents (Gutenberg books stay whole). Chunking happens at sharding time.
- No shuffling across sources. The training-time mix is decided in Phase 3.

## Decisions

### D1. Dataset choices and version pinning

- **FineWeb-Edu `sample-10BT`** rather than the full dataset: it is a random 10B-token sample,
  enough for both stages, and its 28.5 GB is downloaded file by file, only as far as needed.
- **Cosmopedia v1** rather than v2 (from `smollm-corpus`). v1 has a separate `stories` subset
  whose weight we can set, and that suits the RPG tone. v2 has no such split and is 122 GB.
  Subset weights live in the config. The default leaves out `auto_math_text` (math-heavy,
  little value for this model) and gives `stories` an above-average weight.
- **`sedthh/gutenberg_english`** rather than `manu/project_gutenberg`, because only it has the
  catalogue metadata (`locc`, `subjects`, `bookshelves`, author dates) needed for the fiction and
  public-domain filters.
- Every source is pinned to a **commit SHA** (`revision`) in the config. A missing revision fails
  with a clear error; it never falls back to `main`.

### D2. Download: `huggingface_hub`, file by file

`hf_hub_download(repo_type="dataset", revision=<sha>)` fetches one parquet file at a time into
`data/corpus/raw/<source>/`. It resumes partial downloads by itself. While one file is cleaned,
the next one downloads in a background thread (prefetch depth 1).

Rejected alternatives:
- `datasets` streaming: no control over file order, and no file-level resume.
- `load_dataset` with a full download: fetches whole subsets (28.5 GB or more) even when far less
  is needed.

Raw files are kept after processing, so changed cleaning rules can be re-applied without
downloading again (decision 2's risk). Disk is not a constraint.

### D3. Reproducible order: a recorded plan, then a cursor

For each source, the first build lists the parquet files at the pinned revision, sorts them by
path, shuffles them with the config seed (per-subset for Cosmopedia, interleaved by weight), and
writes that list to `data/corpus/<source>/plan.json`. Every later build reads the plan and never
lists the files again, so the order cannot change. Documents are taken in plan order, then in row
order within each file.

Progress is a **cursor**: (plan index, row index) of the next unread document, stored in
`data/corpus/<source>/state.json`. Extending the corpus means continuing from the cursor.

### D4. Output: parquet shards, written atomically

`data/corpus/<source>/{val,train}-NNNNN.parquet`, zstd-compressed, with the columns `id`,
`source`, `text`, `est_tokens` and `sha1`. A shard closes after a fixed number of estimated tokens
(default about 100M). Each shard is written to `*.parquet.tmp` and then `os.replace`d. After that,
`state.json` (shard list, cursor, counters) is rewritten the same way. A crash therefore leaves at
most one orphan `.tmp` file, which is deleted on start, and the cursor still points at the start of
that shard's documents.

- **Resume** reloads `state.json` and continues from the cursor. Because shards are cut by token
  count, not by input file, a resumed build produces exactly the same shards.
- **Extension:** a build that reaches its target closes its last shard, even if it is short.
  Extension then starts a new shard, so earlier files are never rewritten (byte-for-byte
  requirement).
- **Lowering the target** below what `state.json` records is refused.

Parquet over JSONL: it is columnar (status reads only the counters and `sha1` without loading
text), compressed, and fast with pyarrow.

### D5. Validation slices come first

The first `val_tokens` (default 5M estimated tokens per source) of each source's order go to
`val-*.parquet`, then training starts. Because the validation slice sits at the start of the fixed
order, extension can never change it. The dedupe set (D7) spans val and train, so they stay
disjoint even when the source contains repeats.

### D6. Token estimate: characters ÷ 4

`est_tokens = ceil(len(text) / 4)` for every source, which is the documented rule. It is simple,
the same for all sources, and close to BPE token counts for English. Phase 2 replaces it with
real counts from our tokenizer, and the targets may then be re-tuned. FineWeb's `token_count`
(GPT-2) is not used, so all sources are counted the same way.

### D7. Cleaning and exact dedupe

All sources:
- Unicode NFC normalization, strip, at most two consecutive blank lines.
- Drop documents shorter than `min_chars` (default 200).
- Exact dedupe: SHA-1 of the cleaned text against all earlier documents of that source. On resume,
  the hash set is rebuilt from the `sha1` column of existing shards, which is cheap because the
  column is read on its own.
- Every drop is counted by reason in `state.json`.

Gutenberg:
- Keep only books whose `locc` starts with `PR`, `PS` or `PZ` (English, American and juvenile
  literature) or whose `subjects`/`bookshelves` contain "Fiction".
- Keep only books where every author has a death year `≤ death_year_cutoff` (default 1955),
  parsed from patterns like `1859-1930`. A missing year excludes the book.
- Remove any leftover `*** START/END OF THE PROJECT GUTENBERG …` blocks and license paragraphs.
- Join hard-wrapped lines inside paragraphs (single newline → space; blank lines kept as
  paragraph breaks).

### D8. Config and CLI

`configs/corpus.yaml` is loaded into frozen dataclasses and validated before any network call:
the shares sum to 1 (±1e-6), the targets are positive, the sources and subsets are known, and
every revision is set.

Fields: `target_tokens`, `val_tokens`, `shard_tokens`, `seed`, `min_chars`, `out_dir`, and per
source `repo`, `config` or `subsets` with weights, `revision`, `share`. Gutenberg also has
`death_year_cutoff` and `locc_prefixes`.

The CLI follows Phase 0's lazy-import style:
- `dndllm corpus build [--config configs/corpus.yaml] [--source NAME]`, which builds all sources
  or one.
- `dndllm corpus status [--config …] [--json]`, which reads only `state.json` and never touches
  the network.

### D9. A fetcher seam for tests

The builder takes a `Fetcher` with two methods: `list_files(source) -> [path]` and
`fetch(source, path) -> local parquet path`. The real implementation wraps `huggingface_hub`. Tests
use a `LocalFixtureFetcher` that serves tiny parquet files generated in `tmp_path`, so every
requirement (mix, determinism, extension, resume after an injected crash, val disjointness,
Gutenberg filters, config errors) is tested offline in seconds. One optional real-network smoke
test is marked `network` and skipped unless asked for (a new pytest marker, skipped by default
like `gpu`).

## Risks / Trade-offs

- **[Hugging Face rate limits or network drops during hours of downloading]** →
  `hf_hub_download` resumes partial files, the builder retries each file 5 times with backoff,
  and a failed run is resumable (D4). `HF_TOKEN` is used if set, for higher limits.
- **[The sandbox proxy blocks Hugging Face's file CDN (Xet/LFS storage hosts)]** → the long build
  runs in the user's own terminal or outside the sandbox. If it must run under Claude, add the
  CDN host the error names to the sandbox's allowed domains (`/sandbox`).
- **[A pinned revision is deleted upstream]** → the build fails clearly and nothing already built
  is lost. We pick a new SHA, and the plan files record which revision was used.
- **[Messy Gutenberg metadata excludes good books]** → acceptable, since PD English fiction is
  ~1B+ tokens and we need 0.3–0.7B. The status report shows the counts by drop reason, so a filter
  that is too strict is visible.
- **[Some Gutenberg books are still under copyright somewhere]** → the conservative 1955 author
  death cutoff (life+70 as of 2026), plus the dataset's own copyright-header filter.
- **[Characters ÷ 4 is off for some sources]** → the reports label it an estimate, and the shares
  are re-tuned with real token counts in Phase 2.
- **[ODC-By requires attribution]** → `NOTICE` gets attribution lines for FineWeb-Edu, Cosmopedia
  and the Gutenberg dataset in this change.
- **[pyarrow and huggingface_hub add install size]** → both are standard and small next to torch.

## Migration Plan

New code and new `data/corpus/` only; nothing existing changes. Rollback means removing the
`corpus` package, the CLI group and `configs/corpus.yaml`, and deleting `data/corpus/`.

## Open Questions

- Exact default Cosmopedia subset weights (e.g. `stories` 0.3 vs 0.4 of the Cosmopedia share).
  This is a config value we can change without touching specs or code.
- Validation size per source (5M estimated tokens by default). Also just config.

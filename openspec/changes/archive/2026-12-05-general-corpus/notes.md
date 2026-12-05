# general-corpus — build notes

## 3B stage, built 2026-12-05

`uv run dndllm corpus build` with `configs/corpus.yaml` (target 3B estimated tokens), run by the user.
Unauthenticated Hugging Face access (no `HF_TOKEN`); no retries were needed.

- **Time:** about 15 minutes (plan written 16:01, last state 16:17).
- **Disk:** 21 GB in `data/corpus/`, git-ignored:
  - raw downloads 15.4 GB (FineWeb-Edu 8.1 GB, Cosmopedia 3.9 GB, Gutenberg 3.4 GB);
  - shards 4.9 GB (FineWeb-Edu 3.4 GB, Cosmopedia 1.0 GB, Gutenberg 0.5 GB).

| Source | Train docs | Train tokens | Val docs | Val tokens | Dropped |
|---|---|---|---|---|---|
| fineweb_edu | 1,783,725 | 2.10B (21 shards) | 4,485 | 5.00M | duplicate 15,586; too_short 3 |
| cosmopedia | 686,261 | 600.00M (6 shards) | 5,756 | 5.00M | too_short 207 |
| gutenberg | 3,046 | 300.01M (3 shards) | 55 | 5.12M | not_fiction 6,277; author_not_public_domain 2,635; too_short 16 |

`dndllm corpus status`: every source at 100%, `pending: none`.

## Observations

- Gutenberg keeps about 25% of the books it reads (fiction by authors who died by 1955), so it
  read about 11 of its 37 files for 300M tokens. The 7B stage needs about 700M Gutenberg tokens:
  roughly 26 files, still inside the dataset.
- FineWeb-Edu `sample/10BT` has about 0.9% exact duplicates, all removed.
- Gutenberg documents still start with title pages and printer or transcriber notes (outside the
  Gutenberg license markers). That is acceptable for pretraining; revisit if it shows up in samples
  from the model.
- Found while checking real data before the build: about two thirds of the books in
  `sedthh/gutenberg_english` mark each wrapped line with a blank line. `gutenberg_text` detects this
  and rejoins the lines (covered by a test).

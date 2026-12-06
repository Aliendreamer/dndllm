# Notes: real-data runs

## 6.2 Domain-weight report (2026-12-06)

`dndllm tokenizer report --sample-chars 100000000` (a tenth of the full sample per tokenizer):
2 min 45 s for three tokenizers, peak memory 7.8 GB. Machine: WSL2 limit 48 GB, 12 threads.

Tokens per word on the validation sets (lower is better):

| set         | w=0   | w=0.10 | w=0.25 |
|-------------|-------|--------|--------|
| fineweb_edu | 1.354 | 1.358  | 1.363  |
| cosmopedia  | 1.290 | 1.293  | 1.298  |
| gutenberg   | 1.537 | 1.539  | 1.543  |
| dnd         | 1.544 | 1.426  | 1.398  |
| cosmere     | 1.499 | 1.374  | 1.341  |

0 → 0.10: D&D −7.6%, Cosmere −8.3% tokens, general +0.3%.
0.10 → 0.25: D&D −2.0%, Cosmere −2.4% more, general +0.4% more.

Term splits as found mid-sentence (pieces at w=0 / 0.10 / 0.25):
Roshar 3/1/1, spren 2/1/1, Stormlight 2/1/1, Radiant 2/1/1, Kaladin 3/2/2, Allomancy 3/1/1,
Scadrial 3/1/1, Tiamat 3/1/1, Mordenkainen 6/1/1, Strahd 3/1/1, beholder 2/1/1,
mind flayer 3/2/2, Bigby's Hand 4/3/3, Eldritch Blast 5/4/2, +2 longsword 5/4/3,
Armor Class 18 6/5/5. Dice and numbers are identical at every weight (digits split by design;
Qwen2's rule also makes the space before a number its own token).

### 0.10 vs 0.15 (user asked, same sample size)

| set         | w=0.10 | w=0.15 |
|-------------|--------|--------|
| fineweb_edu | 1.358  | 1.359  |
| cosmopedia  | 1.293  | 1.294  |
| gutenberg   | 1.539  | 1.543  |
| dnd         | 1.426  | 1.413  |
| cosmere     | 1.374  | 1.357  |

0.10 → 0.15: D&D −0.9%, Cosmere −1.2%, general +0.1–0.3%. All 20 test terms split identically.

## 6.3 Full tokenizer training (2026-12-06)

`dndllm tokenizer train`, domain weight 0.10, 1e9 characters: **1 min 54 s**, peak memory
**6.1 GB**. Sample characters: fineweb_edu 630.0M, cosmopedia 180.0M, gutenberg 90.2M,
dnd 72.6M, cosmere 27.4M (domain = 10.0%). Vocabulary 32,768. `tokenizers` 0.23.3.
Fingerprint `ca1df91d982467ff645878d61ede39d83da63f011b22c0c244b57f77352b9a39`.
Spot checks: " Roshar", " Tiamat", " Mordenkainen" are one token each; chat markers stay single
tokens in the saved tokenizer.

Encoding speed (FineWeb sample, 20k docs, in memory): 1.84M tokens/s, 4.48 chars/token →
the full ~3B-token build estimated at ~30 min.

## 6.4 Full token build (2026-12-06)

`dndllm tokens build` with tokenizer `ca1df91d982467ff`. The first run stopped after 17 FineWeb
files (orphan `.tmp` left); the re-run removed the orphan, kept the 17 files and finished the other
20 in **15 min 19 s** at a peak memory of **6.1 GB** (≈1.0–1.6M tokens/s, slower while tests ran).
On disk: **5.0 GB** in `data/tokens/` (git-ignored; `git status` shows nothing under `data/`).

| source      | split | files |      docs |        tokens |
|-------------|-------|------:|----------:|--------------:|
| fineweb_edu | train |    21 | 1,783,725 | 1,869,405,568 |
| fineweb_edu | val   |     1 |     4,485 |     4,418,267 |
| cosmopedia  | train |     6 |   686,261 |   453,781,751 |
| cosmopedia  | val   |     1 |     5,756 |     3,773,605 |
| gutenberg   | train |     3 |     3,046 |   289,489,862 |
| gutenberg   | val   |     1 |        55 |     5,572,741 |
| dnd         | train |     1 |    14,835 |     4,221,348 |
| dnd         | val   |     1 |       305 |        78,610 |
| cosmere     | train |     1 |     4,357 |     1,497,180 |
| cosmere     | val   |     1 |        86 |        26,801 |

Total **2,632,265,733 tokens** (estimate was ~3B). Train mix: FineWeb 71.4%, Cosmopedia 17.3%,
Gutenberg 11.0%, D&D 0.16%, Cosmere 0.06% — domain text must be up-weighted at training time.

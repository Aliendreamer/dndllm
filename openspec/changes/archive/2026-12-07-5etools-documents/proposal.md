# Proposal

## Why

The model exists for D&D, but D&D is only about 4.2M of the 2.63B training tokens, and there are
no more sources to find. A copy of 5etools (v2.28.0, committed encrypted in `sources/5etools/`)
holds the full text of 98 adventures (≈5.1M tokens) and about 40 books that the reviewed
canonical entities do not cover (≈1M tokens). That roughly doubles the D&D text. Adventures also
add long narrative prose about places, people and plots, which the rulebooks do not have. With
more domain text, Phase 3 can give D&D a larger share of training before the repetition gets
harmful.

## What Changes

- New `dndllm 5etools build` command. It reads the 5etools book and adventure JSON in `sources/5etools/`,
  read-only, and writes D&D training documents to a separate folder (`data/dnd_5etools/`,
  committed git-crypt encrypted) in the shared document schema.
- One document per titled section (chapter, section, subsection), cut again when too long, as
  the Cosmere documents are.
- 5etools markup becomes plain text:
  - inline tags such as `{@creature goblin|MM}` and `{@dice 2d6}` become their display text;
  - lists, tables, read-aloud boxes, sidebars and quotes become plain-text layouts;
  - images and other layout-only entries are dropped;
  - embedded reference blocks (stat blocks, spells, rules) become one line with their kind and
    name;
  - recipes, crochet patterns and card decks that the books point to get their full text, read
    from `recipes.json`, `homecrafts.json` and `decks.json` (also copied into `sources/5etools/`).
- A config lists every 5etools book and adventure, either mapped (title, setting, book kind) or
  skipped with a reason.
  - Skipped: the books canonical already covers, adventures printed inside those books, the
    five DM screens, and the Rick and Morty book and adventure.
  - Kept: everything else, including the cookbooks, crochet patterns, tarot deck and card guide.
- Edition tagging: material published from the 2024 Player's Handbook (2024-09-17) onward is
  written for 2024; earlier material is written for 2014. These documents all name the edition
  "both", like D&D supplements.
- Validation (≈2%) and quiz (≈5%) hold-out sets, drawn with a seed and spread over books and
  chapters. They are stable across builds, as in the existing D&D and Cosmere documents.
- The new source `dnd_5etools` is added to the tokenizer config's domain sources. It gets its
  own token files with `dndllm tokens build --source dnd_5etools`. The current tokenizer is kept
  (no retraining).

Out of scope: stat blocks (monsters, spells, items) of sources canonical does not cover, which
need a stat-block renderer and are a follow-up change; Q&A from the new documents; homebrew and
prerelease content.

## Capabilities

### New Capabilities
- `dnd-5etools-documents`: turning the 5etools book and adventure JSON into edition- and
  setting-tagged D&D training documents with stable hold-out sets.

### Modified Capabilities
- `token-shards`: the per-source token files gain the `dnd_5etools` source, whose validation
  file goes to validation and whose documents (train and quiz) go to training.

## Impact

- New package `dndllm/fivetools/` (config, rendering, sections, build, report), a new CLI
  command, and `configs/5etools.yaml` listing every source.
- `dndllm/tokenizer/config.py` (`DOMAIN_BUILD`) and `configs/tokenizer.yaml` (`domain_dirs`)
  gain the new source.
- Reuses `dndllm/documents.py` (schema, hold-out assignment, writing) and the shared text
  cleaning. No new dependencies.
- New data: `data/dnd_5etools/` (committed encrypted, as set up by the encrypted-data change)
  and `data/tokens/dnd_5etools/` (git-ignored). The 5etools folder is read-only input, committed
  only encrypted.

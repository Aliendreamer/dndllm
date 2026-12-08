# Proposal

## Why

The 5etools adventures name 672 embedded stat blocks ("Stat block: <name>"), but their full text is
in the 5etools bestiary, which we do not read. Many of these creatures, and some spells and items,
are in no canonical D&D entity, so the model never sees them. The roadmap's knowledge quiz asks for
monster AC and HP, which needs the stat facts drilled as template pairs. The canonical entities'
`fields` are copies of the 5etools JSON, so the existing templates can read 5etools entries
almost as they are.

## What Changes

- The bestiary, spells and items JSON of 5etools v2.28.0 is copied into `sources/5etools` (git-crypt
  encrypted, like the books).
- `dndllm 5etools build` also writes one document per monster, spell and item that the canonical
  entities lack:
  - an entry takes the setting of its source in `configs/5etools.yaml`; entries of skipped sources
    are skipped. Entry sources that are not book or adventure ids (`PSX`, `TftYP`, …) are mapped
    in the config, as aliases of a listed source or as their own entries;
  - an entry is also skipped when the canonical entities have the same name and type in the same
    edition, or when an earlier 5etools source already has it;
  - "copy of X with changes" monsters are resolved for the common change modes. Entries that
    apply a creature template, or use an unknown mode, are skipped and counted;
  - the document is a header plus the rendered stat block, spell or item, with `type` Monster,
    Spell, MagicItem, Item, Weapon or Armor, and book kind `bestiary`, `spells` or `items`;
  - entry documents join the same hold-out sets (2% validation, 5% quiz).
  - the build also writes each entry document's 5etools fields.
- Q&A reads those fields for the 5etools input and makes template pairs from them with the existing
  templates. These documents also get model-written pairs through the player prompt.
- After the build, the token files are rebuilt. The Q&A pilot and full run need the user's go-ahead.

Out of scope: monster lore (`fluff` files), generic item variants (`magicvariants.json`), other
5etools categories (feats, races, backgrounds, …), and expanding "Stat block:" lines inside the
adventure sections.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `dnd-5etools-documents`:
  - Configured source mapping: entry sources and aliases.
  - New: entry documents (which entries, canonical overlap, copy resolution, rendering).
  - Document metadata: entry types and book kinds.
  - Hold-out sets: entries are drawn too.
  - Build report: entry counts and skips by reason.
- `qa-pairs`:
  - Sources and settings: reads the 5etools entry fields.
  - Template pairs for stat facts: also for 5etools entry documents.

## Impact

- **Code:** `dndllm/fivetools/` (config, a new entry reader with copy resolution, entry rendering,
  build, report) and `dndllm/qa/sources.py`. The canonical D&D build is unchanged.
- **Config:** `configs/5etools.yaml` gains entry-source mappings and the canonical folder to
  compare against.
- **Data:** about 3,000 more documents in `data/dnd_5etools/` and an entry-fields file; new
  source JSON in `sources/5etools/`, both git-crypt encrypted. The token files need a rebuild.
- **GPU:** none for the build. Q&A for the new documents is a few GPU hours, on the user's go-ahead.

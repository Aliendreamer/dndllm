# Design

## Context

- **5etools build today** (`dndllm/fivetools/`, spec `dnd-5etools-documents`): one document per
  titled section of the mapped books and adventures in `configs/5etools.yaml`. Documents have
  `type` "Section", `edition` "both", and `source_edition` from the publication date. Hold-out is
  stratified by chapter. `Renderer` already turns 5etools entries and inline tags into plain text,
  including `spellcasting` blocks.
- **Canonical entities** (`../DndMcpAICsharpFun/books/canonical`, read-only, listed in
  `configs/dnd.yaml`): `fields` is the 5etools JSON of the entity (`size: ["M"]`,
  `hp: {average, formula}`, `cr`, …). `edition` is "Edition2014" or "Edition2024".
- **Q&A templates** (`dndllm/qa/templates.py`): `facts(type, fields)` per type (Monster, Spell,
  MagicItem, Weapon, Armor, Item, …). A pair is kept only if its value is in the document text.
  `load_sources` reads fields only for D&D documents today.
- **The data, measured 2026-12-08** (5etools v2.28.0 at `/mnt/e/downloads/5etools-v2.28.0/data`):
  - Monsters: 4,454 entries in 105 sources. 1,824 are from skipped sources, 147 match canonical
    by name and edition, 40 repeat an earlier 5etools entry, 177 apply a creature template, 55
    have a source not in the config. That leaves about 2,211 to keep.
  - Spells: 40 kept (896 from skipped sources).
  - Items: about 654 kept (1,969 from skipped sources).
  - 1,137 monsters are "copy of X with changes". The change modes are replaceTxt 801,
    replaceArr 176, appendArr 113, prependArr 50, removeArr 38, replaceSpells 13, addSkills 9,
    appendIfNotExistsArr 7, addSpells 6, setProp 2, insertArr 1 and removeSpells 1.
  - Entry sources that are not index ids: `PSX`/`PSZ`/… (the config writes `PS-X`), `TftYP` (the
    config lists each chapter, e.g. `TftYP-TFoF`), and a few sources with no book or adventure
    (MFF, MCV1SC–MCV3MC, MisMV1, ESK, SADS, VD, HAT-LMI, RoTOS, EET).

## Goals / Non-Goals

**Goals:**
- Every kept entry is one document whose text contains the values its template pairs ask about.
- The existing section documents, their ids and their hold-out assignments are unchanged.

**Non-Goals:**
- Resolving creature templates (`_templates`) or `magicvariants.json`.
- Legendary-group (lair and regional) text, and the `fluff` lore files.
- Expanding "Stat block:" lines inside adventure sections.

## Decisions

### D1. Entries in the same build, read from three more data files

- **Copy:** `sources/5etools/` gets `bestiary/bestiary-*.json` and `bestiary/index.json`,
  `spells/spells-*.json` and `spells/index.json`, `items.json` and `items-base.json`. These are
  copied from the same v2.28.0 download and recorded in `sources/5etools/VERSION`.
- **Read:** every bestiary file is read, including skipped sources, because a kept copy can name a
  base in a skipped source (MM, MTF).
- **Why the same build:** it reuses the renderer, the config and the hold-out store, and adds no
  new Q&A or token input (approach A, chosen by the user).

### D2. Which entries are kept, in order

1. **Source:** the entry's source is looked up in the config. Book and adventure ids match
   directly. An `entry_sources` list in the config maps the rest:
   - `{id: PSX, alias: PS-X}`: the entry takes that source's setting, title and skip;
   - `{id: MFF, setting: …, title: …}`: a source of its own;
   - `{id: …, skip: "<reason>"}`: skipped.

   An entry source listed nowhere stops the build, naming it, as for books.
2. **Skipped source:** the entry is skipped and counted as "skipped source".
3. **Canonical:** the entry is skipped when a canonical entity has the same name (case ignored),
   the same type family (monster, spell, item) and the same edition. The edition is the entry
   source's `source_edition` against canonical `Edition2014`/`Edition2024`. Counted as "in
   canonical".
   - The canonical folder and files come from `configs/dnd.yaml`: the 5etools config gains
     `dnd_config: configs/dnd.yaml`, so the list of canonical books lives in one place.
4. **Earlier 5etools entry:** the same name and type family in the same edition from a source
   earlier in the config's order is kept once. Counted as "duplicate entry".
5. **Copies:** resolved as in D3; a failure is counted by reason.

- **Why name matching:** canonical ids and 5etools have no shared key. A false match loses one
  creature, and a missed match costs one repeated stat block. Both are cheap, and the report
  shows the counts.

### D3. Copy resolution

- `_copy: {name, source, _mod, _preserve}` names a base entry, which may itself be a copy. It is
  resolved recursively, from all bestiary files.
- The base's fields are taken, the copy's own fields override them, and `_mod` is applied:
  - `"*"` with `replaceTxt` replaces text in every string;
  - per-field modes: `replaceArr`, `appendArr`, `prependArr`, `insertArr`, `removeArr`,
    `appendIfNotExistsArr`, `setProp`, `addSkills`, `addSpells`, `replaceSpells` and
    `removeSpells`.
- **Skipped, counted:** `_copy._templates` (creature templates), an unknown mode, or a base that
  cannot be found.
- **Why not templates:** 177 entries need the template file's own modes (scalar maths on CR and
  HP), and a wrong resolution gives wrong stat facts, which are the point of this change.

### D4. Entry documents

- **Text:** `header(setting, title, (<kind heading>, name))` then the rendered entry. Kind
  headings are "Bestiary", "Spells" and "Items".
  - **Monster:** size, type and alignment; "Armor Class", "Hit Points", "Speed"; the six
    abilities; saves, skills, resistances and immunities, senses, languages; "Challenge"; then
    traits, spellcasting, actions, bonus actions, reactions and legendary actions with their
    names.
  - **Spell:** level and school, casting time, range, components, duration, entries, "At Higher
    Levels" / "Using a Higher-Level Spell Slot", classes when given.
  - **Item:** type, rarity and attunement, weight, value and properties when given, entries.
  - The lines use the canonical texts' words ("Armor Class 12", "Hit Points 13 (3d8)",
    "Challenge 1/4"), so the existing templates find their values.
- **Metadata:** `type` is Monster, Spell, or for items Weapon (`weaponCategory`), Armor (item type
  LA, MA, HA or S), MagicItem (any other rarity than none or unknown) or Item. `book_kind` is
  `bestiary`, `spells` or `items`. `book` and `book_title` are the entry's source. `name` is the
  entry name, and `source_edition` comes from the source.
- **Id:** `document_id(source, (<kind heading>, name))`, the same rule as sections.
- **Why own book kinds:** they keep stat blocks apart from sections in reports and pilot samples,
  and they send these documents to the player prompt, not the adventure prompt.
- **Duplicates:** entry texts go through the same "stored once" rule as sections.

### D5. Fields for Q&A

- **Output:** the build writes `data/dnd_5etools/fields.jsonl`, one line per entry document
  `{"id": …, "fields": …}`, sorted by id with sorted keys, so rebuilds stay byte-identical. The
  fields are the resolved entry without `_copy`, `source`, `page` and other provenance keys.
- **Q&A:** `load_sources` reads it, when present, into the same `fields` map as the D&D entities,
  keyed by document id. `template_pairs` is unchanged.
- **Alternative:** a JSON column in `documents.parquet`. Rejected because the document schema is
  shared by every corpus.

### D6. Hold-out

- Entries join the same assignment store. The stratum is `chapter` for sections and
  `book · type` for entries, so the sets spread over sources and entry types. The quiz set still
  takes only documents with no warnings. Existing assignments do not change.

### D7. After the build

- Rebuild the token files (`dndllm tokens build`); no tokenizer retraining.
- Q&A pilot (`qa pilot --source dnd_5etools`) and the full run only on the user's go-ahead.

## Risks / Trade-offs

- **[Rendering misses a value]** → template pairs are dropped as "value not in text". The task
  measures the drop rate on entry documents against the canonical monsters' and fixes the
  renderer where it is higher.
- **[Name matching misses reprints with a changed name]** ("Goblin Boss" vs "Goblin Boss (2024)").
  → Cheap: one repeated stat block. The report shows "in canonical" per source.
- **[Copy modes resolved wrongly]** → unit tests per mode on real-shaped entries, and a read of
  several resolved copies (Archduke Zariel of Avernus) next to their base.
- **[More model-pair GPU time]** about 2,900 short documents, about 2 to 3 hours. Only on the user's
  go-ahead.

## Migration Plan

- Rebuild the 5etools documents. The section documents and their hold-out sets stay the same,
  and entry documents are added.
- Rebuild the token files.
- Rollback is reverting the change and rebuilding.
- `data/qa` holds only the pilot cache, which stays valid.

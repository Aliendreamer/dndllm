# Notes

## Calls made while applying

- **Own entry sources need an edition:** an `entry_sources` entry of its own (MFF, MCV1SC, …) has
  no publication date in the 5etools indexes, so it gives `edition: "2014"` or `"2024"`. The spec
  delta says so.
- **Text replacement leaves item names alone:** a `"*"` replaceTxt ("sword" → "dagger") renamed
  the action "Longsword", so the next change (replace "Longsword") found nothing. 5etools replaces
  in text only, so names are kept (3 animated objects resolved by this).
- **Entry duplicates are keyed by name and body:** the stat block body has no name (it is in the
  header), and different creatures can share a block. Sections are still keyed by body alone.
- **Shared helpers:** `read_json` and `source_edition` moved to `fivetools/files.py`, so the new
  entries module and the build can both use them without an import cycle.
- **Template bug found:** an alignment written as a list of objects (with chances) crashed
  `alignment_words` in the Q&A templates. The canonical data never had one; a full Q&A run would
  have stopped. Fixed with a test (such an alignment is an unparsed field).
- **Spells carry their classes** from `spells/sources.json` (in `fields.classes` and the text).

## 5.2 The real build (2026-12-08)

`dndllm 5etools build`: about 5 s.

| Kind | Kept | Skipped source | In canonical | Duplicate entry | Template copy |
| --- | ---: | ---: | ---: | ---: | ---: |
| monster | 2,262 | 1,824 | 148 | 39 | 181 |
| spell | 40 | 896 | 0 | 0 | 0 |
| item | 666 | 1,969 | 4 | 8 | 0 |

- Copies: 946 monster copies and 53 item copies resolved. 181 template copies are skipped, and no
  copy failed on an unknown change or a missing base.
- Documents: 22,834 (19,866 sections, unchanged, + 2,968 entries), 8.34M estimated tokens
  (+1.04M). Entries: train 2,775, quiz 145, val 48.
- Sections: all 19,866 keep their text (sha1) and their hold-out set.
- Warnings: 2 entries with the unknown tag `hitYourSpellAttack`.
- `fields.jsonl`: 2,968 rows.
- Rendering gaps seen in the data: 31 monsters with no alignment, 41 with no challenge and 5 with
  no armor class (named NPCs whose 5etools entries lack them).

## 5.3 Template pairs on entry documents (templates only, no model)

| Documents | Kept | Value not in text | Rate |
| --- | ---: | ---: | ---: |
| 5etools Monster | 28,651 | 15 | 0.1% |
| canonical Monster | 22,867 | 51 | 0.2% |
| 5etools Spell / Weapon / Armor / MagicItem / Item | 270 / 521 / 78 / 520 / 141 | 0 | 0% |

- The 15 monster drops are all swarms: the text says "swarm of Tiny beasts" (as the books do) and
  the template wants the word "beast". Left as is.
- About 30,200 new template pairs in all.

## 5.4 Token files

`dndllm tokens build --source dnd_5etools --retokenize` (about 7 s, only that source):

- dnd_5etools train: 22,386 documents, 7,938,192 tokens (was 19,466 and 6,810,549);
- dnd_5etools val: 448 documents, 157,491 tokens (was 400 and 139,109);
- all sources: 2,640,361,416 tokens (was 2,639,215,391), tokenizer `ca1df91d982467ff`.

## Simplify and code review (2026-12-09)

- Simplify: the stat-block renderer now uses the Q&A templates' helpers and tables (`int_value`,
  `plural`, `TIME_UNITS`, `NO_RARITY`, `ABILITIES`, `ARMOR_TYPES`, `price_coins`) instead of
  copies, so text and template answers cannot drift. The rebuilt documents were byte-identical.
- Review fixes, each with a test:
  - replaceTxt reads JavaScript's `$1` and `$$` in the replacement (only template copies use it
    today, so no document changed);
  - a change the data cannot take (a JavaScript-only regex, a non-numeric challenge for
    addSkills, a setProp path through a list) is counted as "unknown change" instead of stopping
    the build;
  - skills read "Sleight of Hand", not "Sleight Of Hand" (55 monster documents changed; counts,
    hold-out sets and token counts unchanged);
  - an unreadable `fields.jsonl` (an encrypted checkout) stops Q&A with the git-crypt unlock hint.
- Left as found: lair actions and regional effects are not rendered (legendary groups are a
  non-goal); `_preserve` is ignored; the fields file is written right after the documents, not in
  one atomic step with them.

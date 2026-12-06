# 5etools-documents decisions (archived 2026-12-07)

Adds D&D book and adventure prose from 5etools v2.28.0 (`sources/5etools/`, git-crypt) as its own
source `dnd_5etools`, next to the canonical entities (`mem:decisions/dnd-documents`). The full
design is in `openspec/changes/archive/2026-12-07-5etools-documents/design.md`. The spec is
`openspec/specs/dnd-5etools-documents`.

## Decisions (D1–D9)
- **D1:** its own package `dndllm/fivetools/`, command `dndllm 5etools build`, output
  `data/dnd_5etools/` and token source `dnd_5etools`. Kept separate so Phase 3 can weight
  adventures apart from the canonical rules.
- **D2:** `configs/5etools.yaml` lists every one of the 159 index ids in build order, either mapped
  (setting, book_kind core|supplement|setting|adventure|extra, optional title) or `skip: <reason>`.
  An id missing from the config stops the build. Config order decides which duplicate wins.
- **D3:** section = titled entry down to 3 levels; deeper titles become heading lines. Above
  `max_tokens` (1500) a section is cut at its next titled level. A section with nothing titled
  inside stays whole however long: 129 of 19,466 documents are over 1500, the largest about 12.6k
  (ToA random encounters). Accepted by design.
- **D4/D5:** inline tags follow one general display-text rule plus an exception table. Entry types
  are rendered, and image, gallery, hr and hex types are dropped. Unknown tags or types leave a
  `tag:`/`entry:` warning in `checks_failed` (which keeps them out of quiz). The real build has no
  warnings.
- **D5a:** recipe, crochet and deck pointers are expanded to full text from recipes.json,
  homecrafts.json and decks.json. Creature stat blocks stay one line (bestiary is a follow-up).
- **D6:** a skip list, not overlap detection. Skipped: 18 canonical books, adventures printed
  inside them, 5 DM screens, and the Rick and Morty books (36 skipped in all).
- **D7:** `edition` is "both"; `source_edition` is 2024 when published >= 2024-09-17.
- **D8:** id `<source>/<heading path>` with ` #n` for repeats. Exact duplicate bodies are kept
  once, for the first source in config order. Hold-out via shared `assign(stratum=chapter)`
  (per book, then by chapter).
- **D9:** `dnd_5etools` is in `DOMAIN_BUILD` and `domain_dirs`. The tokenizer fingerprint is
  unchanged (`ca1df91d982467ff`).

## Measured (2026-12-07)
- **Sources:** 123 mapped, 36 skipped.
- **Documents:** 19,866 (train 18,478, quiz 988, val 400), about 7.13M estimated tokens.
- **Dropped:** empty 282, duplicates 468; 679 sections were cut for size. The build takes about 4 s.
- **Tokens:** train 19,466 docs / 6,810,549; val 400 / 139,109. That is about 1.6× the canonical
  D&D (4.30M). Adventures are about 83% of the documents, Forgotten Realms about half.

## Follow-ups
- Q&A pairs from these documents (qa sources read only dnd and cosmere for now).
- Stat blocks (bestiary, spells, items) from sources the canonical entities do not cover.
- Shared helpers: `header`, `document_id`, the document dict and the report helpers are
  near-copies of the Cosmere ones. `_assert_clean_fail` is copied in four CLI test files.

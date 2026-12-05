# dnd-documents decisions (Phase 1, change 2)

Turns the canonical D&D entities into edition-tagged training documents.
Builds on `mem:decisions/phase-1-data`, decision 3 (canonical entities as D&D source).

Source measured 2026-12-05 (`../DndMcpAICsharpFun/books/canonical/*.json`, read-only, skipping
`.overrides/.report/.errors/.warnings/.bak`): 20 books with entities (`dragonborn-slice.json` is
empty), 18,043 entities, about 4.5M tokens (chars/4).
- Editions: 14,395 are 2014 and 3,648 are 2024.
- Each entity has `canonicalText`: the PDF page text, hard-wrapped, with 2,146 entities containing
  split words ("dam-\nage") and scanning errors ("!evel", "SHape", a dropped capital that reads
  "ALADINS").
- Each entity also has `fields`: parsed structure. 14,804 of the entities have joined `entries`
  paragraphs.
- Quality signals: `disposition` is Accepted 15,198 / Declined 1,351 / missing 1,494 (all
  SRD, `dataSource` ""); `needsReview` is true for 334; `checks` records failed automatic checks
  (the top one, text-complete, failed for 5,382).
- `settingTags` is empty everywhere.

## 1. Which text becomes the document. Decided 2026-12-05: B (canonicalText, cleaned)

- **A. canonicalText as it is.** Pro: nothing to build. Con: the model learns line wraps, split
  words and scanning errors as real D&D text.
- **B. canonicalText, cleaned** ← chosen.
  - Rejoin wrapped prose lines and split words.
  - Keep the line structure of stat blocks and spell headers, since that layout is real D&D format.
  - Fix only scanning errors that can be fixed safely and generically.
  - Pros: keeps the book's wording and layout; the same approach worked for Gutenberg.
  - Cons: some scanning errors survive; prose and stat-block lines need per-type rules (about 5
    types).
- **C. Render the text from `fields`.**
  - Pro: the cleanest, most consistent text.
  - Cons: needs a renderer for 24 types; about 18% of entities have no `entries`; some fields are
    mis-parsed; it drops whatever the parser missed and doesn't read like the books.
- **D. Re-extract the text from the PDFs** (raised by the user). Rejected: the user spent months
  cleaning this data in the C# project, and a fresh extraction is unlikely to do better.

Why B: real book wording and layout at a fraction of C's cost. The leftover noise is small next to
3B tokens of clean general text.

## 2. Which entities to keep. Decided 2026-12-05: A + C (keep what the review accepted, tag failed checks)

What was found:
- The 1,351 `Declined` entities are almost all Lore "(trimmed text)" copies of sections kept in full
  elsewhere, plus some misread fragments such as pull-quotes. About 257k tokens.
- The 334 `needsReview` entities are all SRD entries with empty text.

Options:
- **A. Keep everything not Declined and not empty** ← chosen. The user's months of review are the
  authority: whatever was accepted stays, failed checks included. About 4.2M tokens. Con: some
  entities run on into a neighbouring section, which repeats a little text; harmless for pretraining.
- **B. Also drop entities that failed serious checks** (text-complete, table-cut,
  neighbour-absorbed). Rejected: it removes about 6,000 entities (a third of the D&D text), most of
  them reviewed and accepted, and the D&D text is small (about 4.5M tokens).
- **C. Record failed check names in each document's metadata** ← chosen together with A. Changes
  nothing for pretraining, but lets later stages (Q&A generation, the decision-5 quiz hold-out) skip
  doubtful entities.

## 3. The SRD. Decided 2026-12-05: A (left out of the training documents)

What was found: all 1,494 SRD entities have empty `canonicalText`; only structured `fields` exist,
and 782 of them have `entries`. Their types are unreliable (Mirror Image is typed Item, Wild Shape
is typed Monster). Its content is a free excerpt of the 2014 PHB/MM/DMG, which we already have as
page text.

- **A. Leave it out** ← chosen. Nothing is lost (it's already in PHB/MM/DMG 2014, in the books'
  own wording), there is no duplicated text, and no `fields` renderer is needed.
- **B. Render it from `fields`.** Rejected: needs the renderer, carries the wrong types, and
  mostly duplicates core text.
- **C. Use it later as structured facts for template Q&A.** Open option for the `qa-generation`
  change; the core books' own `fields` may do just as well.

## 4. How system, edition and source reach the model. Decided 2026-12-05: B (header line in the text)

Why it matters: a model sees only the text; metadata columns are invisible to it. After decisions
1–3, 15,198 entities are kept (about 4.2M tokens). Of the 3,441 kept 2024 entities, 1,774 share a
type and name with a 2014 entity (Monster 428, Lore 416, Spell 374, MagicItem 320, Rule 115, …),
and the rules often differ between them.

- **A. Metadata only.** Rejected: the model can't tell 2014 from 2024 and blends them.
- **B. A short header line at the top of every document, plus the same metadata columns** ← chosen.
  Example:
  `D&D 5e (2024) · Player's Handbook · Spell: Ice Storm`, then a blank line, then the text.
  The model ties content to its edition and book, and prompts (and later SFT/Q&A) can steer it with
  the same header. The format extends to other systems (`Cosmere RPG · Stormlight · …`). Cost:
  about 15 tokens per document, roughly 250k tokens, about 6% of the D&D text.
- **C. A header on only some documents.** Rejected: more moving parts for little gain; the 3B
  tokens of general text already provide plenty of unlabelled prose.

## 5. Setting and book tags (metadata only). Decided 2026-12-05: A, refined by the user

- **A. Setting per book, in metadata only** ← chosen. The header from decision 4 is unchanged; the
  book name in it already signals the setting.
- **B. Setting in the header too.** Rejected: redundant for 5 of the 6 setting books and makes the
  header longer.
- **C. No setting tags.** Rejected: inconsistent with Cosmere, and nothing could filter by setting.

User refinement: setting-neutral books are not "none". They are the generic D&D **Multiverse**. A
second tag, `book_kind`, records what kind of book each is.

Metadata for every D&D document:
- `system`: "D&D 5e"
- `edition`: 2014 | 2024
- `setting`: an open list (same idea as Cosmere's Stormlight | Mistborn)
- `book_kind`: core | supplement | setting
- `book`: code and title
- `type`: entity type
- `checks_failed`: list of failed checks (decision 2)

Book mapping:

| book_kind | Books | setting |
|---|---|---|
| core | PHB, DMG, MM (2014 and 2024) | Multiverse |
| supplement | Xanathar's, Tasha's, Mordenkainen's Tome of Foes, Monsters of the Multiverse, Fizban's, Bigby's, Elemental Evil Player's Companion | Multiverse |
| setting | Sword Coast Adventurer's Guide | Forgotten Realms |
| setting | Eberron: Rising from the Last War | Eberron |
| setting | Explorer's Guide to Wildemount | Exandria |
| setting | Guildmasters' Guide to Ravnica | Ravnica |
| setting | Strixhaven: A Curriculum of Chaos | Strixhaven |
| setting | Van Richten's Guide to Ravenloft | Ravenloft |

`book_kind` is also meant for Cosmere later (core rulebook vs setting guides).

## Decision 6 — Edition of supplements and setting books (2026-12-05)

Options:
- A. Keep the edition the book was written for (all supplements and setting books are 2014) in
  the header and metadata. Pro: factual; tells apart content reprinted with changes in 2024 (e.g.
  College of Glamour, `xge` vs `phb24`). Con: the model learns supplement content as 2014-only.
- **B (chosen by the user).** Only core books (PHB, DMG, MM) are edition-specific. Supplements and
  setting books are usable with both 2014 and 2024 rules, and more are coming (new settings, e.g.
  WoW, Star Wars).

Implemented as:
- Header: core books keep `D&D 5e (2024) · …`; supplements and settings get `D&D 5e · <title> · …`.
- Metadata: `edition` is `2014` | `2024` | `both`; new column `source_edition` keeps the C# edition.
- The rule follows `book_kind` (core = edition-specific), so new books need no extra config.
- Edition balance is judged on core books only: 2024 core 3,440 documents vs 2014 core 3,541.

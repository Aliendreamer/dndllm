# Design

## Context

- **Existing D&D documents:** they come from the reviewed canonical entities
  (`../DndMcpAICsharpFun/books/canonical`, 19 books). They include Rule and Lore entries, so those
  books' prose is already covered.
- **Cosmere documents:** they are cut into one document per titled section, with stable
  hold-out sets drawn per chapter.
- **Shared code:** both builds share `dndllm/documents.py` (SCHEMA, `assign`, `chapter`,
  `PATH_SEP`, `write_documents`, `BuildError`), `dndllm/text.py` (`clean_text`, `est_tokens`,
  `text_sha1`) and `dndllm/config_util.py`.
- **5etools v2.28.0** (`sources/5etools/`, committed git-crypt encrypted by the encrypted-data
  change; read-only):
  - The indexes `books.json` (61 books) and `adventures.json` (98 adventures) give each source's
    `id`, `name`, `group`, `published` date and, for some adventures, a `parentSource`.
  - The text lives in `book/book-<id>.json` and `adventure/adventure-<id>.json`. Each file's
    `data` is a list of chapters, each a nested tree of `section` and `entries` objects with
    names.
  - There are about 30 entry types: `entries`, `list`, `table`, `insetReadaloud`, `inset`,
    `quote`, `statblock`, `image`, and others.
  - There are about 50 inline tags, most commonly `{@creature}`, `{@area}`, `{@item}`,
    `{@spell}`, `{@dc}`, `{@skill}`, `{@book}`, `{@dice}`, `{@adventure}`, `{@i}` and `{@b}`.
- Measured, at ≈4.5 characters per token:
  - adventures ≈5.1M tokens;
  - books canonical does not cover ≈1.0M tokens;
  - the 18 books canonical covers ≈1.7M tokens. These are skipped.
- **Tokenizer and token files:** the tokenizer is trained and fixed (fingerprint
  `ca1df91d982467ff`). Token files exist for 5 sources. Domain sources are wired through
  `DOMAIN_BUILD` in `dndllm/tokenizer/config.py` and `domain_dirs` in `configs/tokenizer.yaml`.

## Goals / Non-Goals

**Goals:**
- Turn every useful 5etools book and adventure into section documents in the shared schema, with
  no markup left.
- Reuse the existing hold-out, writing and estimate code. Only the reading and rendering are new.
- Get the new source tokenized without retraining the tokenizer and without touching the other
  token files.

**Non-Goals:**
- Stat blocks, spells and items as their own documents. Embedded stat blocks become one line.
  Rendering the bestiary is a follow-up change.
- Q&A from these documents. The Q&A config only reads the D&D and Cosmere configs; extending it
  is a later change.
- Detecting overlap between 5etools text and canonical PDF text automatically. The skip list
  handles it (D6).
- Homebrew, prerelease and Unearthed Arcana content.

## Decisions

### D1. A separate package, source and output folder
- **What:** `dndllm/fivetools/` (a Python package cannot start with a digit), the CLI command
  `dndllm 5etools build`, output `data/dnd_5etools/`, and the source name `dnd_5etools`.
- **Why:** the user asked for its own spec. Separate token files let Phase 3 weight adventures
  and rulebooks differently, and the canonical D&D build stays untouched.
- **Alternative:** merge into the `dnd` build. Rejected: it couples two very different readers
  (reviewed entities vs. markup trees) and their hold-out files.

### D2. The config lists every source, in build order
- **File:** `configs/5etools.yaml` has these fields:
  - `source_dir`;
  - `out_dir`;
  - `seed`, `val_fraction`, `quiz_fraction`;
  - `max_tokens`;
  - `sources`: a list of `{id, setting, book_kind, title?}` or `{id, skip: reason}` entries.
- **Book kinds:** core, supplement, setting, adventure and extra. "Extra" covers cookbooks,
  crochet, the tarot deck, card guides and Sage Advice. It lets training filter them later
  without dropping them now.
- **Order:** the list order is the build order. It decides which duplicate wins (D8). Books
  come first, then adventures by publication date.
- **Strictness:** every id in both indexes must appear exactly once. This matches
  `configs/dnd.yaml` and `configs/cosmere.yaml`: a new 5etools release with new sources fails
  loudly instead of being silently left out or silently included.
- **`source_dir`:** `sources/5etools`, the repo's encrypted copy of v2.28.0. The path is
  relative and works in any unlocked checkout. It is read-only input, like the books.

### D3. Sections follow the source's own heading depth
- **Levels:** level 1 is the chapter (a top-level item in `data`). Level 2 is a titled
  `section` or `entries` object directly inside it, and level 3 is the next named level. These
  three levels start documents.
- **Deeper titles:** a titled entry below level 3 becomes a heading line inside the text.
- **Text without a title:** text before a level's first titled child is a document of its own
  under the parent's heading path.
- **Long sections:** a section over `max_tokens` (default 1,500 estimated tokens, the same as
  Cosmere) is cut at its next titled level. A section with nothing titled inside it stays whole,
  however long it is.
- **Heading paths:** they join the names with `PATH_SEP`, so `documents.chapter` works unchanged
  for hold-out strata.
- **Why:** this is the same granularity as the Cosmere documents. 5etools trees are already
  structured, so the font-size rules Cosmere needs are not needed here.

### D4. Inline tags: one general rule plus a small table
- **General rule:** `{@tag a|b|c}` renders as the display part when the tag has one (for most
  tags the third field, e.g. `{@creature goblin|MM|goblins}` → "goblins"), otherwise the first
  field. Nesting is handled from the inside out.
- **Exceptions, in a table:**
  - `{@dice 2d6}` and `{@damage 2d6}` → "2d6";
  - `{@dc 13}` → "DC 13". (Revised in 6.3: the plan assumed the text already said "DC". None of
    the 8,641 uses in the data has it, so the tag prints it.)
  - `{@hit 5}` → "+5";
  - `{@chance 50}` → "50 percent";
  - `{@b x}` and `{@i x}` → "x";
  - `{@note x}` → "x";
  - `{@5etoolsImg …}` and `{@link text|url}` → the text;
  - `{@area text|id}` → the text;
  - `{@comic…}` → the text.
- **Unknown tags:** they fall back to the first field and record a warning `tag:<name>`.
- **Why:** almost all ~50 tags follow the general rule. The exceptions are the ones whose
  output must read like the printed book.

### D5. Entry types: render known layouts, drop layout-only ones
- **Rendered:**
  - `entries` and `section`: a title line (if not the document's own heading), then the
    children;
  - `list`: "- item" lines;
  - `table`: a caption line, a header line, and row lines with cells joined by " | ";
  - `insetReadaloud`: the text as is;
  - `inset` and `variant`: the title as a heading line, then the text;
  - `quote`: the text, then "— by";
  - `statblock`: "<kind>: <name>", e.g. "Stat block: Goblin" for creatures and
    "Recipe: Hogs in Bedrolls" (revised in 6.3: there are 672 creature blocks, plus 231 recipes,
    117 variant rules, 55 spells and others);
  - `flowchart`: the name and text of each block (adventure chapter summaries);
  - `item`: "name. entry text".
- **Dropped:** `image`, `gallery`, `hr` and the hex-grid types. They carry no prose.
- **Unknown types:** their plain strings are kept and a warning `entry:<type>` is recorded.
- **Cleaning:** the result goes through `clean_text` (NFC, blank-line limit), the same cleaning
  every corpus gets.

### D5a. Full text for recipes, crochet patterns and card decks
(Added in 6.3, after the user saw a cookbook recipe reduced to its intro and one line.)
- **Data:** `recipes.json` (241 recipes), `homecrafts.json` (20 crochet patterns) and
  `decks.json` (34 decks, 711 cards), copied from the same 5etools v2.28.0 download into
  `sources/5etools/` and committed encrypted like the rest. That is about 330k more tokens.
- **Lookup:** by kind, name and source, ignoring case. A card id is `name|set|source`; when the
  source is left out, the deck's source is used.
- **Amounts:** `{=amountN/flags}` takes the ingredient's `amountN`. Numbers become a whole part
  plus a fraction sign (0.5 → ½, 1.33 → 1⅓). The `x` flag spells a whole number as a word, and
  `t` starts it with a capital letter ("{=amount1/xt} 12-ounce bottle" → "One 12-ounce bottle").
  `{@unit n|egg|eggs}` picks the singular when n is 1.
- **Only pointers are expanded.** Card decks whose text the books already print (the tarot deck,
  the Tarokka deck, the Deck of Many More Things card guide) are left as they are. Recipe intro
  text comes from the book itself, so the `fluff-*.json` files are not needed.
- **Creature stat blocks stay one line.** Their text is in the bestiary. Whether to add the
  creatures that only appear in adventures is on the ROADMAP, to discuss.

### D6. Skip list instead of overlap detection
- **What is skipped:**
  - the 18 books canonical covers: PHB, MM, DMG, XPHB, XDMG, XMM, XGE, TCE, MTF, MPMM, FTD, BGG,
    SCAG, ERLW, EGW, GGR, SCC, VRGR;
  - adventures whose `parentSource` is one of those books (e.g. KKW in GGR; ToR, DD, FS and US
    in EGW; EFR in ERLW), because the canonical extraction of those books already holds them;
  - the five DM screens;
  - RMR and RMBRE (Rick and Morty).
- **Kept:** Elemental Evil Player's Companion is a canonical book but not a 5etools book, so it
  needs no entry.
- **Why:** canonical text comes from PDFs and 5etools text from markup, so exact-body
  deduplication cannot find their overlap. The overlap is whole books, which a list states
  plainly and reviewably.

### D7. Edition by publication date
- **Rule:** `source_edition = "2024"` when `published >= 2024-09-17` (the 2024 Player's
  Handbook release), otherwise `"2014"`. `edition` is always "both".
- **Why:** supplements, settings and adventures work with either rules version. This matches
  how dnd-documents tags non-core books. The cut-off is a named constant, not config.

### D8. Ids, duplicates and hold-out reuse `dndllm/documents.py`
- **Id:** `<source id>/<heading path>`, with ` #2`, ` #3` added for repeated paths in the same
  source. It is stable across builds of the same data.
- **Duplicates:** exact duplicate bodies (by `text_sha1`) are kept for the first one in config
  order and counted as "duplicate". This catches reprints, e.g. Tales from the Yawning Portal
  pieces repeated in other sources.
- **Hold-out:** `assign(..., stratum=chapter)` with seed and fractions. `holdout.json` records
  them, and a changed seed is refused. `write_documents` writes `documents.parquet` (train and
  quiz) and `validation.parquet`, the layout the token builder already reads for domain sources.
- **Warnings** go into `checks_failed`, which the quiz rule already reads.

### D9. Wiring into the tokenizer and token files
- **Changes:** add `"dnd_5etools": "dndllm 5etools build"` to `DOMAIN_BUILD`, and
  `dnd_5etools: data/dnd_5etools` to `domain_dirs`.
- **Tokenizing:** `dndllm tokens build --source dnd_5etools` uses the current tokenizer and
  leaves the other indexes untouched.
- **Fingerprint:** it does not change, because the tokenizer files are untouched.
- **Effect on a future retrain:** the tokenizer sample would count this source as domain text.
  That is intended: it is D&D text.

## Risks / Trade-offs

- **[Overlap with canonical beyond the skip list:** some other source may reprint large parts of
  a canonical book.] → The report lists documents per source. Any source that looks like a
  reprint can be added to the skip list. Exact reprints within 5etools are deduplicated.
- **[Rendering misses a tag or entry type.]** → Unknown items keep their plain text and are
  counted as warnings in the report. The full-data test checks that no "{@" is left. The task
  list includes driving warnings to a short, reviewed list.
- **[Adventure-heavy text skews the model toward narrative and Forgotten Realms names.]** →
  Separate token files let Phase 3 choose the mix.
- **[Extra-kind material (cookbooks, crochet) is off-topic.]** → It is small (≈90k tokens), the
  user wants it, and `book_kind: extra` allows filtering it later.
- **[A checkout without the git-crypt key has only encrypted blobs in `sources/5etools`.]** →
  The build fails clearly when the index files are not readable JSON, and the hint says to unlock
  the repo.
- **[Copyright: this is WotC text.]** → The 5etools copy and the built documents are
  committed only git-crypt encrypted; the token files stay local and git-ignored.

# Phase 1 (Data) decisions

Decided one by one with the user. Revisions get a dated "Revised" note; originals are kept.

## 1. General English corpus — decided 2026-12-05: C

Purpose: teach the model English and general knowledge before the books (~2.5B tokens for the
125M proving model).

- **A. FineWeb-Edu only** (educational-filtered web). + best-tested source for small from-scratch
  models, clean, simplest (10B-token sample is plenty). − article style, almost no stories/dialogue.
- **B. FineWeb-Edu + Cosmopedia (~75/25)**. + SmolLM recipe (135M model, close to our size);
  adds stories and step-by-step explanations. − synthetic "AI voice", repetitive.
- **C. B + Project Gutenberg fiction (~70/20/10)** ← chosen. + real narrative prose (fantasy,
  adventure, dialogue) closest to GM-style scene/NPC description; tiny extra cost.
  − 1800s/early-1900s language, some scan errors, one more source to clean.

Why C: A/B give English and knowledge, the fiction slice gives the RPG tone; at 10% the downside
stays small. Percentages are config values, not hard-coded, so they can be tuned later.

All three are already plain text on Hugging Face (no PDF extraction): download, filter, clean.

## 2. How much to download — decided 2026-12-05: C (staged)

Rules of thumb: 1 token ≈ 4 chars; download ≈ 2 B/token, clean text ≈ 4 B/token, uint16 shards
2 B/token. Disk is not a constraint (617 GB free on the repo drive).

- **A. Proving model only (~3B tokens, ~20–25 GB, hours).** + fast, enough to prove the pipeline.
  − full model later means redoing everything unless the pipeline can extend.
- **B. Full model up front (~7B tokens, ~50–60 GB, most of a day).** + one download.
  − longest wait before the pipeline is proven; changing cleaning rules means redoing 7B.
- **C. Staged: 3B now, extend to ~7B later** ← chosen. + A's speed now, extend without redoing;
  proving-model data stays identical so results stay comparable. − needs resumable download and
  a fixed, recorded document order.

Why C: A's cost now without B's risk; resumability is needed anyway for multi-hour downloads.

## 3. D&D source text — decided 2026-12-05: B (canonical entities)

Source: `../DndMcpAICsharpFun/books/` (read-only). Measured 2026-12-05:
- `conversion-cache/*.mineru.json`: 19 books, raw page-order text (MinerU items), ~3.9M tokens,
  no edition tags, noisy (page headers, broken words, split tables).
- `canonical/*.json` (skip `.overrides`, `.report`, `.errors`, `.warnings`, `.bak`): 25 books,
  18,043 entities (9,955 Lore, 2,531 Monster, 1,236 Spell, 1,133 Rule, 873 MagicItem, …),
  ~4.5M tokens; each entity has id, type, name, sourceBook, edition, page, srd flags,
  `canonicalText`. Some OCR glitches remain (e.g. "StR 16").

- **A. Extracted books only.** + reads like the real book, in order. − 19 books, heavy cleaning,
  no edition tags.
- **B. Entities only** ← chosen. + more books, cleaner, already deduplicated, edition-tagged
  (hard requirement); same pieces feed Q&A and make entity hold-out easy. − separate passages,
  not flowing chapters.
- **C. Both.** + most text. − same content twice → memorization on a ~4M-token domain; overlap
  hard to remove because the two are cut differently.

Why B: coverage, cleanliness, edition tags, and one shared unit for training text, Q&A and hold-out.
To verify when building: that Lore entities really cover nearly all narrative text of each book.

## 4. Cosmere — tagging decided 2026-12-05; file selection in progress

- **Tagging (approved):** `system: Cosmere`, `setting: Stormlight | Mistborn` (like D&D's
  `edition: 2014 | 2024`), so Roshar and Scadrial rules stay apart. User: Elantris is expected
  next year → the setting tag must be an open list, not a fixed enum. General Cosmere material
  (quick references, rules overviews) gets `setting: none`.
- Folder `Cosmere/` has **no Sanderson novels**: RPG material only (69 PDFs, 71 PNGs, 16 zips).
  `mistborn/` is a second download batch that also holds Stormlight books; its copies are
  owner-password protected (readable, pypdf needs `cryptography`).
  Revised 2026-12-05: after the cleanup only `mistborn/CS007_GM_Rules_Overview.pdf` is encrypted;
  it opens with an empty password and allows copying text (the protected duplicates were deleted).
- Duplicates are mostly the same title in two releases (same page count, different hash), so
  file-hash dedupe is not enough: one chosen file per title.
- User (2026-12-05): keep unique books only; anything we don't need may be removed from both
  `Cosmere/` and `D&D/` (still to confirm the exact list and whether to delete or move aside).
- **File selection — decided 2026-12-05: B** (core books + adventures + magazines; no table
  material). The near-duplicates `The_First_Step_Solo_Edition.pdf` and
  `mistborn/Chasmfiend_magazine_ONLINE.pdf` were dropped (same text twice → memorization).
  Where two releases existed, the unprotected root copy was kept.
- **Done 2026-12-05:** at the user's request ("just delete them") every other file was deleted
  (137 files, 9.1 GB). `Cosmere/` now holds exactly 19 PDFs, 1.3 GB:
  - Stormlight (13): Stormlight Handbook, Stormlight World Guide, Starter Rules (SL015),
    Advanced Adversaries (SL008), Stormlight Scenarios (SL005), Stonewalkers adventure,
    Stonewalkers GM Tools (SL016), Bridge Nine, The First Step, Speak the Words,
    Welcome to Roshar, Chasmfiend magazines 1 and 2.
  - Mistborn (5, in `mistborn/`): Mistborn Handbook, Mistborn World Guide, Welcome to Scadrial,
    Mistborn Legacy (MB003), Mistborn Legacy GM Tools (MB017).
  - General (`setting: none`): `mistborn/CS007_GM_Rules_Overview.pdf`.
- Still open for Cosmere: novels (none owned; separate later choice if the user supplies ebooks).

## D&D/ folder — cleaned 2026-12-05

- User: `D&D/` stays as **source and reference** (future re-extraction), even though training text
  comes from the canonical entities (decision 3).
- Deleted at the user's request: 14 duplicates (`_print` versions, `HOTDQ/` copies, LMoP in
  `Epic/`, SCAG in `Supplements/`, the combined "HotDQ with Supplement"), 245 play-material files
  (character sheets, pregens, AL certs, table tents, quest cards, logsheets, map images/zips/rar),
  the 923 MB CoS `Maps.pdf`, and two non-D&D files (a homework .xlsx, `Stealth.docx`).
- Left: **143 PDFs, 2.0 GB**. Folders: `0 Core`, `core-2024`, `additionalBooks`, `Basic Rules`,
  `SRD`, `Errata and Extras`, `Unearthed Arcana`, adventures (`1 Tyranny of Dragons`,
  `2 Elemental evil`, `3 Rage of Demons`, `4 Curse of Strahd`, `Epic`) incl. ~50 AL modules.
- **Open, revisit decision 3 later:** the canonical entities cover rulebooks only; the ~100
  adventure PDFs (GM-style scenes/NPCs/read-aloud) have no entities → candidate extra D&D source
  extracted from these PDFs. Image-only PDFs needing OCR: Bigby (has entities anyway), 2024
  TDOMT/Dragon Deck, DDEX3-10, DDEX3-11.

## 5. Validation hold-out — decided 2026-12-05: B (two sets, one per test)

Two tests need different data: (1) validation loss = text never seen; (2) knowledge quiz = facts
read in the books but never drilled as Q&A (a quiz on unseen facts measures nothing).
Unit: D&D entity; Cosmere sections once its text is cut.

- **A. ~5% of entities removed completely, used for both.** + simplest. − quiz on unseen facts
  is meaningless; costs 5% of a small domain.
- **B. Two sets** ← chosen: ~2% of entities removed completely (validation loss only) +
  ~5–10% kept in book training but given **no Q&A pairs** (quiz set). + each test measures what it
  should; only 2% of domain text lost. − two ID lists; Q&A step must respect them.
- **C. Whole books held out.** + strictest generalization test. − loses a book of knowledge, quiz
  unanswerable, 2014/2024 overlap leaks anyway.

Rules: both sets stratified by system, edition, book and entity type; drawn with a fixed seed and
saved as ID lists that never change (keeps staged downloads and proving vs full model comparable).
General corpus: a fixed small slice per source (a few million tokens) as its own validation set.

## 6. Q&A pairs — decided 2026-12-05: D (templates + local LLM, checked)

Built from the 18,043 entities, ~3 per entity ≈ 50k pairs for SFT; quiz-set entities
(decision 5) get questions for testing only, never for training.

- **A. Templates from structured fields.** + always correct, free, instant. − robotic; only works
  where fields exist (Lore = 55% of entities, mostly free text → almost no questions).
- **B. Local LLM from entity text** (Ollama in PCC, e.g. Qwen 7–8B). + natural, varied, stays local.
  − can hallucinate → needs automatic grounding check; ~1–3 days GPU, not during training.
- **C. Cloud API (Claude etc.).** + best quality, fastest. − sends copyrighted book text off the
  machine (breaks "books stay local"), costs money. Ruled out.
- **D. A + B** ← chosen: templates for exact stat facts (CR, AC, spell level, range…), local LLM
  for rules and lore, every LLM answer checked against the entity text and dropped on failure.
  + exact where it matters, natural elsewhere, all local. − two generators to build.

Why D: wrong stat facts hurt most and templates make them exact; lore/rules need an LLM; C breaks
the copyright rule.

Revised 2026-12-06 (qa-generation change):
- Scope **A: D&D and Cosmere in one change**, one generator and one run. Cosmere sections have no
  structured fields, so they get LLM pairs only (no templates).
- Model: the **Mistral already loaded in PCC Ollama** (user: same quality as qwen3:8b, faster),
  not qwen3:8b; unloading Mistral would stop the user's other projects. Model name is config.
  Exact tag: `ministral-3-text:8b` (5.2 GB) in container `personalcommandcenter-ollama-1`.
  `http://ollama.pcc.localhost` answered "Bad Gateway" on 2026-12-06 (container up): the
  Traefik route needs fixing, or dndllm needs another address, before generation runs.
- Answer check **A: quote-backed** (2026-12-06). The model returns question, answer and the
  sentence it used, copied word for word; keep the pair only if that sentence is in the source and
  every number, dice expression and capitalised name in the answer is in the source. No judge
  pass. Rejected: B (model judges its own pair: 2x GPU, approves its own errors), C (A then B).
- Pairs per document **B: scaled by length**, 1 per ~150 tokens, min 1, max 6 (config numbers)
  ≈ 39k LLM pairs (D&D 28.9k, Cosmere 10.5k) + D&D template pairs. Rejected A (fixed 3, ≈58k):
  pads short entries with repeats/trivia, skims long sections. Validation docs get none.
- Template pairs **A: one per filled field** (≈40k), with three improvements (user's persona
  idea, 2026-12-06): a `style` column (`stat` for templates, `explain` for LLM pairs) so SFT puts a
  persona/instruction line on stat pairs and the default persona stays natural; full-sentence
  answers with varied wording; a template pair is kept only if its value appears in the document
  text. Rejected B (≤3 fields per entity): fewer drilled stats, and style conditioning removes its
  main argument. Template fields: Monster, Spell, MagicItem, God, Race, Weapon, Armor, Feat,
  Background, Item, Trap; Lore and Rule have free text only.
- Settled as calls: output in git-ignored data/qa/ (train pairs and quiz test pairs in separate
  files); pairs carry system/edition/setting/book columns, rendering into the prompt is SFT's job;
  per-document cache keyed by text + prompt version + model, resumable; ~50-document pilot for the
  user to read and a speed measurement before the full run; Ollama address is config.

Revised 2026-12-07 (5etools-qa change, archived 2026-12-07-5etools-qa, commit 672b541):
- **Third input: the 5etools documents** (approach A: `fivetools_config` in configs/qa.yaml, wired
  like D&D and Cosmere; a general input list waits for the shared-code cleanup). Model pairs only.
- **User intent:** the model gives adventure facts now; adventure-building pairs (proposing actions)
  come later, after the Qwen judge experiment, because invented answers cannot be quote-checked.
- **Adventure prompt by `book_kind == "adventure"`, any system** (Cosmere adventures too), own
  version (`adventure-3`); player prompt unchanged at 4, so its cached replies stay valid. Shapes
  plain 40 / location 20 / situation 20 / running 20; every question must contain the exact title.
- **Tuned in the pilot** (`qa pilot --source dnd_5etools`, 30 adventure + 20 other documents):
  - adventure-2: the example "area K20" leaked into documents without area labels → removed; names
    only as the document writes them. adventure-3: no counting or adding up, digits or words.
  - Check additions (all documents): area labels ("K21") in a question must be in the text; number
    words in an answer must be in the text in words or digits (catches "eleven" = 12 beds − 1,
    keeps "twenty-five gold pieces" for 25 gp). Lone "one" and ordinals are not checked.
  - Final pilot: 95 kept (adventure 50, other 45), 0 title drops, 6.1 s/document; full 5etools run
    ≈ 29 GPU h (all three inputs ≈ 50+ h), only on the user's go-ahead, likely after the judge
    experiment.
- Known, not fixed: the player prompt can ask without naming its subject ("the recipe"); for a
  later player-prompt tuning.

Revised 2026-12-09 (5etools-stat-blocks change, archived 2026-12-09-5etools-stat-blocks):
- **5etools bestiary, spells and items as documents** (approach A: the 5etools build reads them;
  sources/5etools v2.28.0, git-crypt). Each entry takes its source's setting from
  `entry_sources` in configs/5etools.yaml (aliases like PSZ→PS-Z; sources of their own need
  setting, title, edition; or skip). Every source must be listed, or the build stops.
- **Skip order:** source skipped → canonical has kind+name+edition → an earlier 5etools source has
  name+edition → copy cannot be resolved (template copies, unknown change, missing base). All
  counted in the build report. Duplicates after rendering are keyed by name + body (different
  creatures can share a block).
- **`_copy` resolved** (copies.py): replaceTxt keeps item names and `{@tags}` unchanged; JS `$1`;
  any change that cannot apply counts as unknown change, never a guess.
- **Text uses the Q&A templates' words**, and `fields.jsonl` keeps the verbatim 5etools fields, so
  the templates make stat-fact pairs: ~30,200, 0.1% not in text (swarms). Entries with a warning
  never go to quiz; hold-out strata are the entity type.
- Result: 2,262 monsters, 40 spells, 666 items; sections and their sets unchanged; 5etools tokens
  6.8M → 7.9M (total 2.64B).
- Found on the way: an alignment list with chances crashed `alignment_words`; now unparsed.

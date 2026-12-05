# Tasks

## 1. Shared groundwork (design D8, D9; D&D output must not change)

- [x] 1.1 Before any refactor, rebuild the D&D documents and save every document's id and sha1 to a
  scratch file. Verify: the file lists 15,140 documents.
- [x] 1.2 Move the general line-joining rules to `dndllm/lines.py`, taking the layout-line patterns
  as a parameter. D&D passes its stat-block patterns (design D8). Verify: the D&D cleaning tests
  pass unchanged, new tests cover the parameter, and a D&D rebuild matches 1.1 byte for byte.
  Revised 2026-12-05 (user's choice): the move was byte-identical, but it exposed three patterns
  that never matched (bullets, Saving Throws, Condition Immunities). They are fixed, and a bullet
  now continues into a line opening a parenthesis: 84 D&D documents change, ids and hold-outs do
  not.
- [x] 1.3 Move the output schema, atomic writing, the `holdout.json` stability check and the
  hold-out drawing to `dndllm/documents.py`, with the strata key as a parameter (design D9). Verify:
  the D&D hold-out and output tests pass unchanged, and a D&D rebuild matches 1.2 byte for byte.
- [x] 1.4 Add the dependency `pdfplumber`, and `reportlab` as a dev dependency. Verify: `uv sync`
  succeeds, and the licenses are MIT/BSD/Apache in `uv pip show`.

## 2. Config and fixture PDFs (spec: Configured book mapping)

- [x] 2.1 Write the test fixture builder `tests/cosmere_fixtures.py`. It writes small PDFs with
  `reportlab`, using invented text only:
  - a two-column page;
  - headings at several sizes;
  - a drawn triangle icon inside a sentence and one before a heading;
  - a filled box with text;
  - a running header and a page number at the page edges;
  - a stat block with a "Health:" line repeated on several pages.
  It also builds plain-record fixtures (characters, shapes, labelled figures) for the logic tests.
  Verify: a test opens every fixture PDF with pdfplumber.
- [x] 2.2 Write `configs/cosmere.yaml`:
  - the source folder, `data/cosmere`, seed, and fractions 0.02 and 0.05;
  - the heading levels, cut levels and `max_tokens: 1500`;
  - the skip-title list, watermark fonts, logo texts and handwritten fonts;
  - all 19 real PDFs with title, setting (Stormlight, Mistborn, none) and book kind (design D7,
    decisions 3 and 4).
- [x] 2.3 Implement the config loader and validation, reusing `dndllm.config_util`. It checks
  unknown fields, a missing title or setting, files listed twice, fractions outside (0, 0.5) and
  malformed heading levels. Verify with tests: the repo config loads, each invalid field gives an
  error naming it, and an unlisted PDF in the folder stops a build that writes nothing.

## 3. Extraction (spec: Reading order, Icons as tokens, Graphic stat values, Page furniture removed)

- [x] 3.1 Implement the pdfplumber adapter (design D2): page → characters in stream order, filled
  shapes with point counts, and labelled `Figure` nodes with their marked-content IDs. A tag-parsing
  error on a page gives no labels and a `tag-error` warning. Verify: adapter tests on the fixture
  PDFs.
- [x] 3.2 Build lines in stream order (design D3): line breaks, spaces from gaps, dingbat
  placeholders dropped. Verify: the two-column fixture comes out column by column.
- [x] 3.3 Box detection (design D3): text inside a filled rectangle smaller than the page becomes a
  box block. Verify: a fixture test keeps the box text together and marks it.
- [x] 3.4 Icons by label (design D4.1, D4.4): the icon table, case-insensitive with NULs stripped,
  metals, and nearest-character placement. Verify with record tests: "use [free action] to gain
  [1 action] to Disengage", "[1 action] Stonestance", and a lowercase "opportunity" label.
- [x] 3.5 The learned shape catalog and fallback (design D4.2–D4.5): votes, the 3-vote and 90%
  thresholds, on-a-text-line only, and `unknown-icon` warnings with counts. Verify with record tests:
  an unlabelled shape takes the learned token, a split vote is not learned, a shape away from text
  is ignored, and an unknown shape next to text is counted.
- [x] 3.6 Graphic stat values (design D5): stat-pattern labels become text lines; other labels are
  dropped and counted by kind. Verify: a record test puts "Strength 2. Physical Defense 1" into the
  stat block.
- [x] 3.7 Page furniture (design D6): repeated lines only at the page edges, drop caps, watermark
  fonts, digit-only and logo headings, and handwritten lines never headings. Verify with fixture
  tests: the running header and page numbers are gone, and every stat block keeps its "Health:"
  line.
- [x] 3.8 The per-book extraction cache (design D1), keyed by PDF sha256 and extractor version.
  Verify: a second build of the fixture folder does not open the PDFs (the adapter is
  monkeypatched to fail), and a changed PDF is read again.

## 4. Sections (spec: One document per titled section, Front and back matter skipped, Cleaned text)

- [x] 4.1 Heading levels from the config, at most 80 characters, with wrapped headings joined
  (design D7). Verify with record tests for each level and for a wrapped heading.
- [x] 4.2 Sectioning: cut levels, the heading path, and minor headings kept as lines. Verify: the
  fixture sections and paths match the expected list.
- [x] 4.3 Size limit: cut at minor headings with an extended path and a `cut-for-size` warning.
  Verify: a long fixture section becomes several documents.
- [x] 4.4 Skip titles: no documents, counted. Verify: a "Contents" fixture section is skipped and
  counted.
- [x] 4.5 Box sections (design D3). First look at the real Stonewalkers page with the misplaced
  chapter summaries (sample 14) and confirm boxes are filled rectangles. If they are, a box becomes
  its own section under the chapter; otherwise use the inline fallback, and update design D3 to
  match. Verify: a fixture test of the chosen form.
  Revised 2026-12-05: boxes in Stonewalkers are part of the background image, so the inline
  fallback is used; sample 14 was caused by column order, now fixed by ordering blocks by column
  (user's choice, design D3).
- [x] 4.6 Cleaning with `dndllm.lines` and the Cosmere layout-line patterns: soft hyphens become
  hyphens, and duplicate bodies are stored once (first in config order). Verify with tests: a
  wrapped paragraph, a split word, a "Prerequisite:" line, an icon-token line and "thousand-foot-long".

## 5. Documents, outputs and command (spec: Header line, Document metadata, Hold-out sets, Stable hold-out assignments, Reproducible local build, Build report)

- [x] 5.1 Documents: the header (with or without a setting), the shared columns (design D9) and
  the identifiers (design D10). Verify: tests for a Stormlight header, a "none" header, the
  metadata of one document, and repeated headings getting `-2`.
- [x] 5.2 Hold-outs and outputs through `dndllm.documents`, with strata book × chapter. Verify:
  validation and training are disjoint, quiz sections have no warnings, a rebuild is
  byte-identical, a changed seed is refused, and the fixture source folder is unchanged.
- [x] 5.3 The report (spec: Build report), including the learned shape catalog. Verify: a test
  checks the per-book counts on the fixture build.
- [x] 5.4 The `dndllm cosmere build [--config]` command: one-line errors for config and build
  problems, and the report on success. Verify with CLI tests: success, a bad config and an unmapped
  PDF.
- [x] 5.5 README section "Build the Cosmere documents"; add new words to cspell. Verify: cspell
  passes.

## 6. Real books and gates

- [x] 6.1 Hash `Cosmere/` before the build. Run `uv run dndllm cosmere build`, then:
  - verify the folder is unchanged and `git status` shows no data;
  - check about 30 documents by eye across the books: rules, talents, lore, adventures, stat
    blocks, and the cases from samples 9, 13 and 14;
  - tune the config (not the code, where possible) until they read right.
  Record the counts, the learned catalog, the unknown shapes and the observations in
  `openspec/changes/cosmere-extraction/notes.md`.
- [x] 6.2 Run the gates: `uv run ruff check`, `uv run pytest` and cspell, all green. Record the
  counts in `notes.md`.

## Workflow follow-up

- Simplify, code review, gates again, and a report to the user.
- The user approves and checks the outputs; then archive (sync the spec) and commit.

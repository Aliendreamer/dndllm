# Design

## Context

See proposal.md (Why). Decisions are recorded in the Serena memories `decisions/cosmere-extraction`
(1 tool, 2 icons, 3 document unit) and `decisions/phase-1-data` (4 tagging, 5 hold-outs).

What the books are like, measured with throwaway scripts on 2026-12-05:

- **Size:** 19 PDFs, 2,316 pages, about 1.25M tokens, all with a real text layer (no OCR).
- **Tags:** 18 of 19 are tagged for accessibility. The 4-page GM Rules Overview is not.
- **Icons:**
  - An icon is a small filled vector shape; the text layer only holds a `CosmereDingbats` space
    reserving its room.
  - About 3,300 icons carry a label on a `Figure` tag ("Action", "Two Actions", "Reaction",
    "Opportunity", Mistborn metals, …). Some books have almost none, and about 150 pages fail tag
    parsing.
  - A shape catalog found about 4,900 icons. It agreed with the labels on 1,984 of 2,049 labelled
    icons (97%); the main miss was Consequence, which was not in the hand-made catalog.
- **Headings and fonts:** headings are set by font size (chapter 23–24 pt, section 18, subsection
  16, minor 13–13.5, box titles in Laski Bold 12; body 9.5).
- **Sections:** cutting three books at chapter, section and subsection gave sections with a median
  of about 250 tokens, the size of a D&D entity.
- **Speed:** pdfplumber reads all books in about 7–9 minutes.

The working spike scripts live in the session scratchpad: `render3.py` (icons and reading order)
and `sections.py` (sections). The implementation starts from them, test-first.

## Goals / Non-Goals

**Goals:**
- Documents of the same shape and columns as the D&D documents, so later steps treat both systems
  alike.
- Every icon either becomes a token or is counted; nothing is lost silently.
- Re-running after a config change (cut levels, skip list) takes seconds, not minutes.

**Non-Goals:**
- Tables as structured data. Table text comes out as lines, as in D&D.
- Image alt text (art descriptions, logos) as training text. It is dropped and counted.
- Sanderson novels (none are owned; a separate choice if ebooks arrive).
- OCR of image-only pages (none exist in these books).

## Decisions

### D1. Two stages: extract once, then section

**Stage 1, extract**, reads a PDF and writes a per-book JSON cache of lines in reading order. Each
line holds its text (icon tokens already in place), its main font and size, its page, and whether
it sits in a box. The cache is keyed by the PDF's sha256 and the extractor version, in
`data/cosmere/extract/`.

**Stage 2, section**, reads the cached lines and applies the config: heading levels, skip list,
size limit, cleaning, then writes the documents.

Icons are stored as slots (shape signature, plus the label's token when there is one), not as
finished tokens: the shape catalog is learned over every book's labelled icons (D4), so the tokens
of unlabelled icons are filled in at stage 2. The cache key also holds the extraction rules (the
watermark fonts), so changing them re-reads the books.

Why: reading the PDFs takes minutes, while sectioning takes seconds. Tuning cut levels or the skip
list on real books should not re-read 2,316 pages.

Alternative: one pass. It is simpler, but every config tweak costs about 8 minutes.

### D2. PDF reading through plain records

A thin adapter is the only code that touches pdfplumber. It turns a page into plain records:
- characters in stream order (text, font, size, box), with the marked-content ID;
- filled shapes (bbox, point count per path, marked-content ID);
- labelled `Figure` nodes from the structure tree (label and marked-content IDs).

Everything else works on those records. Tests build records directly for the logic. A few small
PDFs, generated at test time with a PDF writer, cover the adapter itself: two columns, a drawn
triangle and a box.

Why: real books never go into tests, and building tagged PDFs in tests is impractical. The records
keep the logic testable without them.

### D3. Reading order is PDF stream order

Characters are read in the order the PDF writes them. A new line starts when the vertical position
jumps by more than 0.6 × font size, or when the text moves back left. A space is inserted when the
gap between characters exceeds 0.2 × font size.

Alternative: sorting by position, as `extract_text` does. That interleaves the columns, which the
spike showed.

Revised 2026-12-05 (user's choice): stream order keeps each column together, but on many pages the
stream draws the right column first (about 150 of 392 Stormlight Handbook pages and 97 of 173
Stonewalkers pages). Lines are therefore grouped into blocks (stream runs going down one column with
no big gap), and the blocks are ordered: full-width blocks split the page into bands read top to
bottom; inside a band, the left column's blocks top to bottom, then the right column's. Order inside
a block stays the stream's. Checked on Handbook pages 7 and 22 and Stonewalkers page 14.

Boxed sidebars: a filled rectangle that is smaller than the page and holds text marks that text as
in a box (`in-box` warning). Revised 2026-12-05 (task 4.5): Stonewalkers draws its boxes as part of
a full-page background image, so boxes cannot be found reliably and do not become sections of their
own: box text stays inline where the reading order puts it. Sample 14 was not a box problem but the
column order above.

### D4. Icons: label first, then learned shape, else report

1. **A labelled `Figure`** whose label is in the icon table becomes that table's token. Labels are
   compared case-insensitively, with trailing NUL characters stripped. Mistborn metal labels become
   lowercase metal tokens (`[steel]`).
2. **Learning the shape catalog:** for every labelled icon, its shape signature (sorted point
   counts per path, width/height rounded to 0.1) votes for the label's token. A signature becomes
   usable when it has at least 3 votes and at least 90% agree.
3. **An unlabelled shape** of up to 14 pt is matched only if it sits on a text line, within 40 pt of
   a character. Shapes away from text are decoration and are ignored.
4. **Placement:** the token goes next to the nearest character on the icon's line: after the
   character on its left, or in front of the character on its right, whichever is closer. That
   puts heading icons at the start of their heading.
5. **An unmatched shape on a text line** adds a `unknown-icon` warning to its section and a count to
   the report.

The catalog is learned across all books of one build and written to the report, so a reviewer can
see what was learned.

Alternatives: a hand-written catalog (missed Consequence and the metals), or labels only (misses a
third of the icons).

### D5. Graphic stat values from labels

A labelled `Figure` whose label matches a stat pattern ("Strength 2. Physical Defense 1",
"Speed 3, Cognitive Defense 2", …) is placed as a text line at its position. Any other label (art
descriptions, logos) is dropped and counted by kind in the report.

### D6. Page furniture

- **Edge lines:** a line in the top or bottom 6% of the page whose text, with digits ignored,
  repeats on at least 8% of the book's pages (and at least 5 pages) is a running header or footer.
  Body lines are never removed by repetition. This is the fix for the lost "Health:" lines.
- **Characters dropped:** drop caps (38 pt and over, when the same letter starts the following
  word), watermark fonts listed in the config ("CORE RULEBOOK VERSION"), and the dingbat
  placeholders.
- **Not headings:** a heading-sized line made only of digits, or of logo text listed in the config,
  is not a heading and is dropped. Handwritten-font lines (EmilyAustin, from the config) are
  in-world notes: they are kept as text but never treated as headings.

### D7. Headings and sections

The heading levels come from the config: a list of minimum sizes per level, with an optional font
filter (chapter ≥ 20, section ≥ 17, subsection ≥ 15.5, minor ≥ 12.5 in Plantin, box title ≥ 11.5 in
Laski Bold). A heading line must be at most 80 characters. Consecutive lines of the same heading
level with no body between them are one wrapped heading.

Cut levels default to 1–3; the heading path holds levels 1–3. A section over `max_tokens` is cut at
its minor (level 4) headings, and the cut parts extend the path with the minor title. Section
titles on the skip list end the current section and drop their content until the next heading of
the same or a higher level.

### D8. Shared line joining with per-system layout lines

The D&D line-joining rules split into a general part (rejoin wrapped lines and split words, keep
bullets and "Label: value" lines) and a per-system list of layout-line patterns. The general part
moves to `dndllm/lines.py`; D&D passes its stat-block patterns. Cosmere passes its own: "Health:",
"Deflect:", "Physical Skills:", "Prerequisite:", lines starting with an icon token, and stat badge
lines.

The refactor is checked by rebuilding the D&D documents: they must stay byte-identical. This was
the altitude finding left for this change in dnd-documents.

Revised 2026-12-05: the move was byte-identical, but its tests showed that three D&D patterns had
never matched: a trailing backslash in the verbose regex escaped the newline instead of the space
(bullets, `Saving Throws`, `Condition Immunities`). The user chose to fix them here, and a bullet
line now continues into a line that opens a parenthesis. 84 of 15,140 D&D documents change (stat
lines and list items get their own lines); ids and hold-out assignments are unchanged.

### D9. Shared documents and hold-outs

The output schema, writing (`documents.parquet`, `validation.parquet`, `holdout.json`, all atomic),
the `holdout.json` stability check and the hold-out drawing move from `dndllm/dnd/` to a shared
`dndllm/documents.py`. The strata key becomes a parameter: D&D keeps book × type, Cosmere uses book
× chapter. As with D8, the D&D output must stay byte-identical.

Columns, the same as D&D's:
- `system` is `Cosmere`.
- `edition` and `source_edition` are empty (Cosmere has no editions).
- `type` is `Section`.
- `name` is the heading path.
- `checks_failed` holds the extraction warnings (`unknown-icon`, `cut-for-size`, `in-box`, `tag-error`).

### D10. Identifiers

A section's ID is `<book key>.<slug of its heading path>`, with `-2`, `-3`, … for repeats within a
book, numbered in reading order. IDs are stable while the books and the cutting rules stay the
same. If a cutting rule changes, IDs can change; `holdout.json` then reports them as missing, and
the new IDs are drawn by the same rule. That is the same trade-off D&D accepted for re-extracted
entities.

### D11. Dependencies

- `pdfplumber` (MIT), which brings `pdfminer.six` (MIT), `pypdfium2` (Apache-2.0/BSD) and
  `cryptography`. One book, `mistborn/CS007_GM_Rules_Overview.pdf`, is stored encrypted (AES) but
  opens with an empty password and allows copying text; `pdfminer.six` decrypts it through
  `cryptography`, so no password and no extra dependency are needed.
- Test-only: `reportlab` (BSD), to write small fixture PDFs.

PyMuPDF was ruled out for its AGPL license (decision 1).

## Risks / Trade-offs

- [Font-size heading rules misread a book with a different layout] → The levels live in the config,
  and per-book section sizes in the report make an odd book stand out. Mapping a book to its own
  levels is a config entry.
- [A learned shape signature is wrong] → It needs 3 votes and 90% agreement. The learned catalog is
  printed in the report and checked on real pages.
- [Stream order is wrong on some pages (right column first)] → Blocks ordered by column (D3, revised),
  checked on real pages; task 6.1 reads documents across every book.
- [Section IDs change when cutting rules change] → Reported as missing, with old assignments kept
  (D10).
- [About 8 minutes for a full extraction] → The cache (D1) makes later builds seconds.
- [The D&D refactor (D8, D9) changes D&D output] → The D&D documents must rebuild byte-identical
  before the refactor counts as done.

## Migration Plan

No migration. This is a new command and new outputs. The D&D refactor is checked by a
byte-identical rebuild. Rollback is reverting the commit; the `data/cosmere/` outputs can be
deleted.

## Open Questions

- Whether art alt text (character and scene descriptions) is worth keeping as lore later. It is
  dropped and counted for now, so it can be revisited from the report.

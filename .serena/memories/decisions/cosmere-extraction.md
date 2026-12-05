# Cosmere extraction decisions

Decided one by one with the user. Revisions get a dated "Revised" note; originals are kept.
Source: `Cosmere/` (19 RPG PDFs, see `decisions/phase-1-data` decision 4). Books stay local.

## Measured 2026-12-05 (spike, scratch scripts only)

- All 19 PDFs have a real text layer: 2,316 pages, about 1.25M tokens. No OCR needed.
- Reading the characters in PDF stream order keeps two-column pages in the right order; sorting
  by position (pdfplumber's default `extract_text`) interleaves the columns.
- **Game icons are lost by plain extraction.** Action costs, reactions, opportunity/complication
  are drawn as small vector shapes; the text layer only has a `CosmereDingbats` space (code 32,
  same width for every icon) reserving room. Roughly 1,200 gaps on 577 of 2,316 pages.
- 18 of 19 PDFs are tagged for accessibility: icons are `Figure` nodes with a label ("Action",
  "Two Actions", "Three Actions", "Free Action", "Reaction", "Always Active", "Special
  Activation", "Opportunity", "Complication", "Consequence", Mistborn metals "Iron", "Steel", …).
  Labels cover ~3,300 icons; some books are barely tagged (Stonewalkers GM Tools, Mistborn Legacy
  GM Tools: 0), ~150 pages fail tag parsing, and the 4-page CS007 overview is untagged.
- Each icon type has a distinct shape (point counts per path, width/height). A shape catalog found
  ~4,900 icons across all books and agreed with the labels on 1,984 of 2,049 labelled icons (97%);
  the main miss was Consequence (not in the hand-made catalog) read as Complication.
- Labels also carry graphic stat values, e.g. "Strength 2. Physical Defense 1" on armor badges.
- Full run over all books: about 7–9 minutes with pdfplumber.

## 1. Extraction tool — decided 2026-12-05: C (pdfplumber / pdfminer.six, MIT)

- A. Reuse the C# project's MinerU service. + same tool as D&D, layout-aware. − needs that shared
  service; still loses the icons (same text layer); ties this repo to the other project.
- B. PyMuPDF. + very fast, font info per span. − AGPL licence vs this repo's Apache code.
- **C. pdfplumber (MIT)** ← chosen. + character-level font, position, marked-content id and the
  accessibility structure tree; licence fits. − slower (minutes), own column/sidebar rules.
- D. Docling. + structure out of the box. − heavy; icons unknown.

## 2. Icons — decided 2026-12-05 (user: "1 ok, 2 ok, 3 ok")

Icons become word tokens in the text, e.g. `[1 action]`, `[2 actions]`, `[reaction]`,
`[opportunity]`, placed where the icon sits (nearest text on its line; before a heading it
precedes).
1. **The accessibility label when the icon has one** (the publisher's own name).
2. **Otherwise its shape**, from a catalog learned automatically from the labelled icons, so
   Consequence, the Mistborn metals and future icons need no hand-written rules.
3. **Every unidentified shape next to text is counted and reported**, so nothing is lost silently.

Why: labels are exact but incomplete; shapes cover every book; together they recover nearly all
icons and the report catches the rest. Why tokens at all: in Cosmere the icons are rules content
(action economy, plot dice); without them sentences keep their shape but lose the fact.

## 3. Document unit — decided 2026-12-05: B (confirmed after sample sections)

Headings are found by font size (same layout family in Stormlight and Mistborn): chapter title
(Penumbra, 23–24 pt), section (18), subsection (16), sub-subsection (13–13.5), box title
(Laski Bold 12); body text 9.5. Drop caps (~57 pt), handwritten margin notes (EmilyAustin font)
and a "CORE RULEBOOK VERSION" watermark are not headings. The accessibility tags mark only a few
headings (20 `H` tags in 120 pages), so tags can't be used for this.

- A. One page. + trivial. − cuts sections mid-sentence; pages mix topics.
- **B. One titled section** ← provisional: cut at section headings, smaller headings stay inside as
  lines, a section over ~1,500 tokens is cut again at the next level; header with a heading path,
  e.g. `Cosmere (Stormlight) · Stormlight Handbook · Character Statistics › Attributes`.
  + same shape as a D&D entity (topic, header, size the model sees whole), so hold-outs, Q&A and
  the training mix work the same for both systems. − levels detected per book; sizes vary.
- C. Every heading starts a document. + fine-grained. − tiny fragments lose context.
- D. One chapter. + most context. − far longer than the context window; too coarse for hold-outs.

User (2026-12-05): "B is probably correct but I haven't read the whole books". Safeguards agreed:
cut levels and the size limit live in the config; the user judges from 10–15 sample sections
(rules, talents, lore, an adventure) before B is final; the report shows section counts and
sizes per book.

Confirmed 2026-12-05 after the user read 14 sample sections (Stormlight Handbook, Mistborn World
Guide, Stonewalkers). Typical section ~250 tokens. Problems found and agreed fixes (user: "ok"):
- Stat blocks lost the Health/Focus/Investiture line: repeated-line removal must only drop lines at
  the top or bottom edge of the page (real running headers, page numbers).
- Attribute values are graphic badges: read their accessibility labels ("Strength 2. Physical
  Defense 1") into the stat block as text.
- Front and back matter (Contents, Index, Glossary and Index, Acknowledgments, Credits) is skipped by
  section title; the list lives in the config.
- Boxed sidebars stored after the main text got the wrong heading path: check on the real page,
  likely make a box its own section under the chapter.
- Decorative chapter numbers, logo text and art captions are not headings; soft hyphens (U+00AD)
  stand for real hyphens.

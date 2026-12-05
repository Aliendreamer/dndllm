# Proposal

## Why

The model must know Cosmere as well as D&D, but the 19 Cosmere RPG books exist only as PDFs, with
no extracted text. A plain text extraction loses the game's icons: action costs, reactions and
plot-die results are drawn as shapes, so a quarter of the pages would teach sentences with holes
in them ("spend 2 focus to gain  for  cognitive tests"). This change turns the PDFs into clean,
setting-tagged training documents of the same shape as the D&D documents, so both systems feed
the same hold-outs, Q&A and training mix.

## What Changes

- **A new command, `dndllm cosmere build`,** reads the books in `Cosmere/` (read-only, never
  committed) and writes documents to git-ignored `data/cosmere/`. It is offline and safe to
  re-run.
- **Every book is mapped in `configs/cosmere.yaml`:** title, setting (Stormlight, Mistborn, or
  none for general material; an open list) and book kind. An unmapped PDF stops the build.
- **Text keeps the book's reading order,** including two-column pages and boxed sidebars.
- **Icons become word tokens** such as `[1 action]`, `[reaction]` and `[opportunity]`, placed where
  the icon sits (decision 2):
  - the publisher's accessibility label when the icon has one;
  - otherwise the icon's shape, matched against a catalog learned from the labelled icons;
  - every unidentified shape next to text is counted in the report.
- **Stat values drawn as graphics** (attribute and defense badges) are read from their labels into
  the text.
- **One document per titled section** (decision 3). Sections are cut at chapter, section and
  subsection headings, found by font size. Smaller headings stay inside as lines, and a section
  over about 1,500 tokens is cut again at the next heading level. The cut levels and the size
  limit are config values.
- **Page furniture is removed:** running headers and page numbers at the page edges, drop caps,
  watermarks, decorative chapter numbers and logo text. Front and back matter (contents, index,
  acknowledgments, credits) is skipped by section title, from a config list.
- **A header line on every document,** for example
  `Cosmere (Stormlight) · Stormlight Handbook · Character Creation › Step 3: Attributes`, and the
  same metadata columns as the D&D documents where they apply.
- **The same hold-out rules as D&D:** about 2% validation, about 5% quiz, stratified, drawn with a
  fixed seed, and append-only.
- **Shared groundwork:** the hold-out and output code, and the line-joining rules, move out of the
  D&D package into shared modules that both builders use. The D&D output does not change.

## Capabilities

### New Capabilities

- `cosmere-documents`: turning the Cosmere RPG PDFs into setting-tagged training documents with
  icons as tokens, plus fixed validation and quiz hold-out sets.

### Modified Capabilities

None. Moving the D&D hold-out, output and line-joining code into shared modules changes no D&D
behavior; the D&D documents stay byte-identical.

## Impact

- **New code:** a `dndllm/cosmere/` package, shared modules for documents and line joining, and the
  `cosmere build` CLI command.
- **Changed code:** `dndllm/dnd/` uses the shared modules (no behavior change).
- **New dependency:** `pdfplumber` (MIT; brings `pdfminer.six`, `pypdfium2` and `cryptography`,
  which reads the one encrypted PDF). Test-only: a small PDF writer to make synthetic fixture PDFs.
- **New config:** `configs/cosmere.yaml`.
- **Data:** outputs and an extraction cache in git-ignored `data/cosmere/`. The source folder is only
  read; book text never leaves the machine.
- **Docs:** a README section for building the Cosmere documents.

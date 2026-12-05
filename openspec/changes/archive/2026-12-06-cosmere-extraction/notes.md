# Notes: real-book build (tasks 6.1, 6.2)

<!-- cspell:ignore darkeyes DYEL WDESIGNING (extraction artifacts quoted from the books) -->

Run on 2026-12-05 with `uv run dndllm cosmere build` over the 19 PDFs in `Cosmere/`.
`Cosmere/` was hashed before and after every build: byte-identical each time. `git status`
shows no data (outputs are in git-ignored `data/cosmere/`).

## Final build (run 3)

- 4,443 documents, 1.68M estimated tokens: train 4,140, quiz 217, val 86.
- Sections: shortest 15, median 265, longest 4,272 tokens. 129 sections were cut for size;
  17 front and back matter sections were skipped; 159 duplicate bodies were stored once.
- Icons: 3,318 by label, 1,415 by learned shape, 1,463 unknown shapes next to text.
- Learned catalog: (4,)/0.8 → 1 action, (8,)/1.4 → 2 actions, (12,)/2.0 → 3 actions,
  (6, 6, 13)/2.1 and /2.2 → always active, (4, 4)/0.8 → free action,
  (3, 3, 3, 3, 9, 15)/1.0 → opportunity, (15,)/1.3 → reaction, (11,)/1.0 → special activation.
- First extraction of all books: 8.5–13 minutes; later builds reuse `data/cosmere/extract/`.

## What the reading showed, and what changed

Run 1 (default config) exposed:

- **Column order**: the stream draws the right column first on many pages (see design D3,
  revised; user's choice). Fixed by ordering blocks by column; sample 14 now reads correctly.
- **Watermark**: "CORE RULEBOOK VERSION" / "ADVENTURE VERSION" (MyriadPro-Regular) became
  chapter headings in 291 documents → `watermark_fonts: [MyriadPro-Regular]`; now 0.
- **Logo and cover text** as headings ("Mistborn®", "stormlight™ stormlight™", "Enjoy!") →
  `logo_texts`; the dice-face row "3 4 5 6" → digit rows with spaces count as decorative.
- **Glossary** of the Stormlight Handbook was one 10,303-token section under the watermark; with
  the watermark gone it is cut properly (longest section now 4,272 tokens, a magazine article).

Run 2 reading (26 documents across every book, stat blocks, talents, plot die, samples 9 and 14,
cut sections) exposed:

- **Rotated text** (map labels, sideways image credits) came out one letter per line → rotated
  characters are dropped in the PDF adapter.
- **Space before punctuation** after a bold run-in ("Skate . You") → removed when rendering.

Run 3: no rotated-letter runs left; the remaining one- and two-character lines are table cells
(numbers, "—"), 18 runs of four or more in all books.

## Known limits (not fixed here)

- **Unknown icons** (1,463): mostly decoration next to text (ornaments by "Contents" and chapter
  titles, table markers, dice faces in GM tools tables). They change no text; the section gets
  `unknown-icon` and stays out of the quiz set. Complication and Consequence share one shape
  (63 vs 106 labels), so unlabelled copies of it cannot be learned and stay unknown.
- **GM Rules Overview** has no tags: its plot-die icons render as "( )".
- **Small caps** in LaskiSans come out with odd capitals ("aleThi darkeyes", "TraITS").
- **Pull quotes and captions** can land inside a paragraph where the stream draws them.
- **Magazines** (Chasmfiend) use their own heading fonts: some articles are one long section
  ("DYEL INTERLUDE", 4,272 tokens) and some titles keep a drop-cap letter ("WDESIGNING").
- **Art alt text** (2,590 labels) is dropped and counted (design: open question).
- **Duplicates follow book order**: a body seen in an earlier book wins, so reordering `books:`
  in the config can move a section to another book and change its id (a new hold-out draw).
- **Wrapped headings** are joined by adjacency: two real headings of the same level directly one
  after the other would read as one title. Not seen in the books read.

## Gates (task 6.2)

After simplify and code review: `ruff check .` clean, `ruff format --check` clean on the change's
files (7 older test files predate this change), `pytest` 323 passed and 3 skipped, `cspell` clean,
`openspec validate --strict` valid. D&D output byte-identical to the agreed 1.2 baseline; Cosmere
documents identical between a warm-cache build and a cold extraction.

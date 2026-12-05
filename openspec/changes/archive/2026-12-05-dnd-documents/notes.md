# dnd-documents — build notes

## Real build, 2026-12-05

`uv run dndllm dnd build` with `configs/dnd.yaml` over `../DndMcpAICsharpFun/books/canonical/`.

- **Time and size:** about 5 seconds; output is `data/dnd/` (git-ignored).
- **Source folder:** sha256 of every file was taken before and after the build; they match.
- **Documents:** 15,140, about 4.45M estimated tokens including the header lines.
  - By edition (decision 6, core books only): 2024 has 3,440 documents (0.83M tokens), 2014 has
    3,541 (0.94M); supplements and setting books are "both": 8,159 (2.68M).
  - By setting: Multiverse 10,619; Eberron 997; Exandria 986; Ravnica 754; Ravenloft 746;
    Strixhaven 534; Forgotten Realms 504.
- **Dropped:** declined 1,351; duplicate 58 (exact same cleaned body as an earlier book's
  entity); empty 0.
- **Skipped:** the SRD (no page text) and `dragonborn-slice.json` (empty).
- **Hold-outs:** validation 305 (2.0%), quiz 756 (5.0%), train 14,079. Rebuilding keeps every
  assignment.

## Tuning the line rules on real pages (design D2)

About 30 documents across types, books and both editions were checked by eye, in two rounds.
Each fix below was found in the samples and covered by a test before the rule changed:

- **Protected lines that are visibly unfinished continue.** A line with an unclosed "(" or a
  trailing "," goes on into the next line, unless that line is itself protected. Examples:
  "Components: V, S, M (a tiny bell and a piece of / fine silver wire)" and
  "Skills Arcana +5, … Perception +2, / Religion +5".
- **"Label: value" lines start new lines.** The 2024 backgrounds' "Ability Scores:", "Feat:",
  "Equipment:" fields had been glued into one paragraph.
- **A line that isn't closed, followed by a lowercase line, continues.** For example, a run-in
  field paragraph: "Trade: Stock Armory. When you issue the Trade / order to this facility".

After tuning:
- No unfinished line is left before a lowercase line, except where the first line is a title
  (325 cases: a title followed by a table header such as "d6 Enemy …" or a gem description; titles
  are never joined by design).
- 6 hyphen-split words remain in 4.46M tokens.

## Known leftovers (from the source text, not fixed here)

- **Tables** come out one cell per line (for example the DMG "Monster Statistics by Challenge
  Rating" table) or as one run-on line. Rebuilding tables would mean guessing the columns; they are
  real data and a small share of the text.
- **OCR mistakes** stay as they are: odd capitals ("GIanT SCorPion", "WIs 14"), "Languages-Challenge
  3". The fixes belong in the C# review.
- **2014 monster stat blocks** sometimes start with the size line and "Armor Class" on one line,
  because the PDF text was already joined that way.

## Code review fixes, measured on the real books

- **Numbers split at a hyphen** ("a 10-" / "foot sphere") were rejoined with a space: 38 places.
  They now rejoin as "10-foot". The 8 places left are real text ("a 2- or 4-hour adventure",
  "a 5- to 20-foot radius").
- **Level-table rows** ("3rd +2 Bard College, Expertise") were glued together in the 2014 class
  tables: 100 places. Rows that start with a level and a bonus are now layout lines. The 2 left
  were already on one line in the source text.
- **Bad source files** (not JSON, an entity missing a field) now stop the build with a one-line
  error naming the file and entity, not a traceback. **An entity ID used twice** stops it too.
- 54 documents changed; the hold-out sets did not (they are keyed by ID).

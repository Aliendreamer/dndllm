# Proposal

## Why

The D&D, Cosmere and 5etools builds each carry their own copy of the same document code: the
header line, repeat numbering of ids, the 17 document fields and the report's opening lines. The
CLI failure check is copied in four test files. Every copy is a place where one
system can drift from the others, and the next game system would add another. This is the last
cleanup before Phase 3.

## What Changes

- `dndllm/documents.py` gains the header line, the repeat numbering of ids and one
  `make_document` that fills every field, including those computed from the text.
- New `dndllm/report.py` holds the report's opening lines and the "missing" line.
- New `tests/cli_helpers.py` holds the CLI "fails cleanly" check copied in four test files.

No behavior changes: the built documents, hold-out sets and reports stay byte-identical.

Out of scope:

- One id format for every system: new ids would redraw the hold-out sets and could move
  validation text into training.
- The report tables: their sorting and columns differ between systems.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None (`skip_specs`: no requirement changes).

## Impact

- **Code:** `dndllm/documents.py`, `dndllm/report.py` (new), and `build.py` and `report.py` in
  `dndllm/dnd/`, `dndllm/cosmere/` and `dndllm/fivetools/`.
- **Tests:** four CLI test files use the shared helper.
- **Data, configs, dependencies:** unchanged.

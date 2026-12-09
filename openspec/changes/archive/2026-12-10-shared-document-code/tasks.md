# Tasks

## 1. Shared document code

- [x] 1.1 Add `header_line`, `unique_id` and `make_document` to `dndllm/documents.py`, test first (D1).
  Verify with tests: header with and without a qualifier; first, second and third use of an id
  with both separators; the computed fields; every schema field but `holdout` is set; a missing
  or unknown field raises.
- [x] 1.2 Use them in the D&D, Cosmere and 5etools builds and delete the copies (D2). Verify that
  the existing build tests pass unchanged.

## 2. Shared report code

- [x] 2.1 Add `dndllm/report.py`, test first, and use it in the three reports (D3). Verify with
  tests for the summary line counts and the missing line (none and some).

## 3. Shared test helper

- [x] 3.1 Add `tests/cli_helpers.py` and use it in the four CLI test files. Verify that no
  `_assert_clean_fail` copy is left and the tests pass.

## 4. Gates

- [x] 4.1 Rebuild the three systems and compare with the baseline (D4). Verify that every file and
  report is byte-identical.
- [x] 4.2 Run `uv run ruff check`, `uv run ruff format --check dndllm` and `uv run pytest`. Verify all
  are green.

## Workflow follow-up

- Simplify pass, code review, user approval, then archive and commit
- Mark roadmap item 3 done

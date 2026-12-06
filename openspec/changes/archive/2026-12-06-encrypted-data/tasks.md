# Tasks

## 1. Tests first

- [x] 1.1 Extend `tests/test_repo_hygiene.py`. Verify the new tests fail before 2.x and pass
  after:
  - These stay ignored: `data/corpus/x.parquet`, `data/tokens/dnd/train-00000.bin`,
    `data/cosmere/extract/x.json`, `runs/x`, `checkpoints/x.pt`, `model.safetensors`, and the
    book PDFs.
  - These are not ignored: `data/dnd/documents.parquet`, `data/cosmere/documents.parquet`,
    `data/qa/x`, `data/tokenizer/tokenizer.json`, `sources/5etools/book/book-x.json`.
  - Every path above that is not ignored has `filter=git-crypt` (checked with
    `git check-attr`).
  - Every tracked file under `sources/` or `data/` has `filter=git-crypt`.

## 2. Repo setup

- [x] 2.1 Write `.gitattributes` (`sources/**`, `data/dnd/**`, `data/cosmere/**`, `data/qa/**`,
  `data/tokenizer/**` → `filter=git-crypt diff=git-crypt`). Narrow `.gitignore`:
  - change `/data/` to `/data/*`;
  - re-include the four data folders and allow `*.parquet` inside them;
  - keep `data/cosmere/extract/` ignored;
  - keep the corpus and tokens ignored.

  Verify that the 1.1 tests pass.
- [x] 2.2 Copy 5etools v2.28.0 `data/book/`, `data/adventure/`, `data/books.json` and
  `data/adventures.json` to `sources/5etools/`, plus a short `sources/5etools/VERSION` holding
  "5etools v2.28.0". Verify that the file counts match the download (61 books, 98 adventures).
- [x] 2.3 Update CLAUDE.md (the committing rule) and the README (unlock with
  `git-crypt unlock <key>`; what is encrypted and what stays local). Point the 5etools-documents
  change's `source_dir` at `sources/5etools` in its design and tasks. Verify by reading the
  diffs.

## 3. Verify before commit

- [x] 3.1 Stage everything and run `git crypt status -e`. Verify:
  - every staged file under `sources/` and `data/` is listed as encrypted;
  - nothing under `data/corpus`, `data/tokens` or `data/cosmere/extract` is staged;
  - for 3 sample staged blobs, `git cat-file -p :<path> | head -c 10` starts with the
    `GITCRYPT` header.
- [x] 3.2 Run the gates (ruff clean; pytest 554 passed, 3 skipped): `uv run ruff check`, `uv run ruff format --check dndllm`,
  `uv run pytest`. Verify they are all green.

## Workflow follow-up

- User approval, then archive (update the `project-tooling` spec) and commit. Do not push until
  the user has checked `git crypt status`.

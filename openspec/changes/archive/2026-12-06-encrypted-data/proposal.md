# Proposal

## Why

The training source JSON and the built documents exist on one machine only. Losing that machine
means rebuilding them, and the 5etools download and the PDF extractions may not be easy to get
again. They are small (about 82 MB), so the repo can carry them, but they are WotC and Cosmere
text and must never reach GitHub readable. git-crypt is already initialised in the repo, but no
file is set to be encrypted yet.

## What Changes

- **Copy 5etools into the repo:** the book and adventure JSON and the two index files of
  5etools v2.28.0 (65 MB) go into `sources/5etools/`, so the repo has a fixed, versioned copy of
  the input the 5etools-documents change reads.
- **Commit the built documents, encrypted:**
  - `data/dnd/` (documents, validation and hold-out files);
  - `data/cosmere/` documents, without the `extract/` cache;
  - `data/qa/`;
  - `data/tokenizer/`.
- **New `.gitattributes`:** marks everything under `sources/` and those data folders for
  git-crypt. These files are only readable in a checkout that has the key.
- **`.gitignore`:** `data/` is narrowed so those folders can be tracked.
  - Still ignored: the general corpus (21 GB, can be downloaded again), token files (5 GB,
    rebuilt in about 15 min), the Cosmere extraction cache, runs, checkpoints and model weights.
  - Book PDFs stay ignored as before.
- **Hygiene tests:** a test fails when any tracked file under `sources/` or `data/` is not set to
  be encrypted, and when the large or generated outputs are not ignored.
- **CLAUDE.md:** the committing rule is updated to match.

Model weights are out of scope. They stay local and are backed up off the repo (for example to
the E: drive), because hosting services may block them.

## Capabilities

### New Capabilities

### Modified Capabilities
- `project-tooling`: "Copyrighted material is never committed" becomes "never committed
  readable". Source data and built documents may be committed only when encrypted. Corpus,
  token files, runs, checkpoints and weights stay out of version control.

## Impact

- New files: `.gitattributes`, `sources/5etools/**` (encrypted), and the tracked data folders
  (encrypted), about 82 MB added to the repo. They are stored encrypted, so git cannot compress
  them or store only the changes between versions.
- Changed files: `.gitignore`, `tests/test_repo_hygiene.py`, `CLAUDE.md`, and `README.md` (one
  line on unlocking with `git-crypt unlock <key>`).
- The 5etools-documents change should read `sources/5etools` instead of the download path.
  Its design and tasks get a one-line update.
- Anyone cloning without the key sees the encrypted files as binary blobs. Code and tests that
  do not read data still work.

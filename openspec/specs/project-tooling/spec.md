# project-tooling Specification

## Purpose

Defines how the dndllm project is installed, run and checked, so every later
phase builds on one reproducible environment and the same quality gates.

## Requirements

### Requirement: Reproducible install
The project SHALL install from a clean checkout with a single command into an isolated environment, using pinned dependency versions recorded in a committed lock file, on Python 3.12.

#### Scenario: Fresh checkout installs
- **WHEN** a developer runs the install command in a fresh clone
- **THEN** all runtime and dev dependencies are installed at the locked versions
- **AND** no system-wide Python packages are modified

#### Scenario: Lock file drift is visible
- **WHEN** a dependency is added or changed
- **THEN** the lock file changes in the same commit

### Requirement: GPU-capable PyTorch build
The installed PyTorch build SHALL support the RTX 5070 Laptop GPU (Blackwell, compute capability 12.0), which requires a CUDA 12.8 or newer build.

#### Scenario: Installed build supports the GPU
- **WHEN** the project is installed on the target machine
- **THEN** PyTorch reports CUDA as available and lists compute capability 12.0 among its supported architectures

### Requirement: Test gate runs without a GPU
The test suite SHALL run on CPU only, finish in under two minutes, and never require a GPU, a network connection, or the source book folders.

#### Scenario: Tests pass on CPU
- **WHEN** the test command runs with no GPU visible
- **THEN** all tests execute and pass, and GPU-only checks are skipped with a stated reason

### Requirement: Lint gate
The project SHALL provide a lint command that checks all project Python code and exits non-zero on any violation.

#### Scenario: Lint violation fails the gate
- **WHEN** code contains a lint violation
- **THEN** the lint command exits non-zero and names the file and line

### Requirement: Copyrighted material is never committed
Copyrighted material SHALL never be committed in readable form.
- Source data (the 5etools JSON) and built training documents MAY be committed only when they
  are encrypted with the repo's git-crypt key.
- Source book PDFs, the general corpus, token files, extraction caches, run outputs,
  checkpoints and model weights SHALL be excluded from version control.

#### Scenario: Generated outputs stay untracked
- **WHEN** a trial run or GPU check writes output files
- **THEN** those files land in git-ignored locations and `git status` shows no new tracked candidates from them

#### Scenario: Committed data is encrypted
- **WHEN** any file under `sources/` or `data/` is tracked
- **THEN** git-crypt encrypts it, and the blob stored in git starts with the git-crypt header instead of readable text

#### Scenario: Large and rebuildable data stays local
- **WHEN** the corpus, token files, the Cosmere extraction cache, a checkpoint or a weights file is written
- **THEN** git ignores it

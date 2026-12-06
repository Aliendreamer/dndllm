# Spec Delta

## MODIFIED Requirements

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

# Spec Delta

## MODIFIED Requirements

### Requirement: Held-out pairs
The pairs of a fixed, seeded share of the pairs file's documents SHALL be left out of training. At
the start, at every validation and at the end, the run SHALL score them, counting answer tokens
only, besides the held-out text of each source.

#### Scenario: Held-out documents
- **WHEN** the config holds out 2% of the documents
- **THEN** 2% of the documents (rounded), the same ones in every run with the same seed and pairs file, have all their pairs scored and none trained on, whichever documents the document builds held out themselves

#### Scenario: Twin pairs of other documents
- **WHEN** a training document has a pair with the same question and answer as a held-out pair, ignoring case and spacing
- **THEN** that pair is not trained on, and the start report gives how many pairs were left out this way

#### Scenario: No held-out documents
- **WHEN** the hold-out share and the pairs file leave no document held out
- **THEN** the run is refused before training, naming `pairs_holdout`

#### Scenario: Scores
- **WHEN** a run with pairs validates
- **THEN** the run log, the console and MLflow show the held-out pairs score next to the held-out text scores

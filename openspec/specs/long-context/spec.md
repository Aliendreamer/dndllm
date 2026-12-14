# long-context Specification

## Purpose
Proof that a model trained for a longer context uses it: later positions of a long window predict as
well as earlier ones, nothing is lost at the old length, and a fact far back in the window is found.

## Requirements

### Requirement: Scores per quarter of the window
At every validation of a run whose context is over 2,048 tokens, the held-out general English SHALL
also be scored per quarter of the window (the loss of the tokens at positions in that quarter), shown
on the screen, in the run log and in MLflow.

#### Scenario: Quarters shown
- **WHEN** a run with a context of 8,192 validates
- **THEN** the log and the screen show four English scores, one per 2,048 positions, next to the usual scores

#### Scenario: Short runs unchanged
- **WHEN** a run's context is 2,048 or less
- **THEN** its validation, log and screen are exactly as before

### Requirement: Scores at the old length
At every validation of a run whose context is over 2,048 tokens, the held-out text of every source
SHALL also be scored in windows of 2,048 tokens, so they compare with the earlier runs' scores.

#### Scenario: Same text, shorter windows
- **WHEN** a run with a context of 8,192 validates
- **THEN** each source gets a second score over windows of 2,048 tokens drawn from the same held-out files as before, shown next to the long score with the number of windows each used

### Requirement: Find the number
At every validation of a run whose context is over 2,048 tokens, the model SHALL be tested on finding
a number in a long passage: a fixed set of seeded passages of held-out English, each with one
sentence stating a five-digit number placed at a set depth, ending with a request for the number. A
passage passes when the model's greedy continuation starts with that number. The share passed SHALL
be shown overall and per depth.

#### Scenario: Depths
- **WHEN** the test runs on a model with a context of 8,192
- **THEN** passages of about 2,000, 4,000 and 8,000 tokens are tested with the number at 10%, 50% and 90% of the passage, and the result per depth and length is in the log and MLflow

#### Scenario: Repeatable
- **WHEN** the test runs twice on the same checkpoint
- **THEN** the passages, numbers and results are the same

#### Scenario: Fits the context
- **WHEN** a passage with its request and the answer tokens would be longer than the context
- **THEN** that length is not tested: every tested passage fits whole

#### Scenario: No long English in the config
- **WHEN** the run's general sources do not include the long English books
- **THEN** the run is refused before training, naming the missing source

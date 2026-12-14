# Spec Delta

## ADDED Requirements

### Requirement: Expected facts of template pairs
Every template pair SHALL carry the facts its answer states, as groups of alternative strings, all
of which were found in the document; a model-written pair SHALL carry none.

#### Scenario: Template pair
- **WHEN** a template pair states a monster's Armor Class of 15
- **THEN** its expected facts hold one group whose alternatives include "15"

#### Scenario: Model-written pair
- **WHEN** a pair is model-written
- **THEN** its expected facts are empty

### Requirement: Partial quiz pairs
`dndllm qa partial` SHALL also write the template pairs of the quiz documents to
`quiz-partial.parquet`, without the model, and SHALL never write them to the training pairs.

#### Scenario: Partial quiz pairs
- **WHEN** `qa partial` runs
- **THEN** `quiz-partial.parquet` holds the template pairs of every quiz document with their expected facts, and `pairs-partial.parquet` holds none of them

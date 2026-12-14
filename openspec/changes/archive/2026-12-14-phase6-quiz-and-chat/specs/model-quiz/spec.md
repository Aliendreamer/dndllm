# model-quiz Specification

## Purpose
Score a trained checkpoint on questions it never trained on, the same way every time, so checkpoints
and runs can be compared and the best chosen.

## ADDED Requirements

### Requirement: Fact matching
An answer SHALL pass a question when every expected fact has at least one variant in the answer,
compared as DndMcpAICsharpFun's `FactMatcher` compares: normalised text, `re:` variants as regular
expressions on the normalised answer, and a numeric variant not glued to other digits.

#### Scenario: Number inside a larger number
- **WHEN** the expected variant is "17" and the answer says "170 feet"
- **THEN** the fact is not matched

#### Scenario: Formatting ignored
- **WHEN** the expected variant is "dc 17" and the answer says "**DC: 17**"
- **THEN** the fact is matched

### Requirement: Quiz scorecard
`dndllm quiz <checkpoint>` SHALL answer with the checkpoint, greedily and stopping at the end-of-turn
marker, every quiz pair with expected facts, every DndMcpAICsharpFun `reference` and `crosscheck`
case, and every configured spot-check, and SHALL report the share passed overall, per system and
edition and per question type for the quiz pairs, and per set and category for the cases. Spot-check
answers SHALL be shown, not scored.

#### Scenario: Scorecard
- **WHEN** a checkpoint is quizzed
- **THEN** the console and a report file in the checkpoint's run folder give the scores, and the report holds every question, its expected facts, the answer and whether it passed

#### Scenario: Same checkpoint, same score
- **WHEN** the same checkpoint is quizzed twice with the same files and settings
- **THEN** the answers and scores are the same

#### Scenario: Quick look
- **WHEN** the quiz is given a limit N
- **THEN** it scores a seeded sample of N quiz pairs across systems and editions, and says that the score is a sample

#### Scenario: Which quiz file
- **WHEN** the full build's quiz file exists
- **THEN** it is used; otherwise the partial quiz file is used; the console and report say which, and a missing quiz file is refused with the command that writes it

#### Scenario: Cases missing
- **WHEN** a DndMcpAICsharpFun case file cannot be read
- **THEN** the quiz is refused, naming the file

#### Scenario: Not a checkpoint
- **WHEN** the path is not a readable checkpoint
- **THEN** the quiz is refused before loading anything else

### Requirement: Scorecard in MLflow
Each quizzed checkpoint SHALL be one MLflow run in its own experiment, with the checkpoint, the
sha256 of the checkpoint and of every question file, the limit, the scores as metrics and the report
as an artifact. When MLflow cannot be reached the quiz SHALL warn and still finish.

#### Scenario: Comparable runs
- **WHEN** two checkpoints are quizzed
- **THEN** MLflow holds two runs in the quiz experiment with the same metric names

#### Scenario: MLflow down
- **WHEN** MLflow cannot be reached
- **THEN** the quiz warns once, finishes, and writes its report file

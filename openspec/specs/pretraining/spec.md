# pretraining Specification

## Purpose
Train the model on the token files in a run that can be stopped and continued without changing its
result, with loss numbers that can be trusted.

## Requirements

### Requirement: Training run configured by file
A training run SHALL be described by a YAML config: model, data, mix, amount of text, batch, learning
rate, and how often to save and validate. An invalid value SHALL be refused naming the field.

#### Scenario: Bad value
- **WHEN** a field is missing, unknown or out of range
- **THEN** the command fails with one line naming the field

#### Scenario: Vocabulary mismatch
- **WHEN** the model's vocabulary size differs from the tokenizer's
- **THEN** the run is refused before training

### Requirement: Data mix
Training windows SHALL come from the general sources and the game sources in the configured shares.
Game sources SHALL share their part by size, so every game text is read equally often. Within a
source, every window SHALL be read once before any is read again.

#### Scenario: Shares hold
- **WHEN** 1,000 consecutive windows are drawn from the start of the run or any later block
- **THEN** each source's count equals its share, rounded to a whole window

#### Scenario: No early repeats
- **WHEN** as many windows are drawn from a source as it has
- **THEN** every one of its windows was drawn exactly once

#### Scenario: Same step, same data
- **WHEN** the batch of a given step is asked for twice, in any order, with the same seed
- **THEN** both are identical

### Requirement: Exact resume
A run SHALL save a checkpoint at the configured interval, at milestones, at the end, and when
interrupted. Continuing SHALL give the same losses as a run that never stopped.

#### Scenario: Stopped and continued
- **WHEN** a run is stopped, continued and finished
- **THEN** its logged losses and final weights equal those of an uninterrupted run

#### Scenario: Ctrl-C
- **WHEN** the user presses Ctrl-C
- **THEN** the current step finishes, a checkpoint is saved, and the command says how to continue

#### Scenario: Crash after the last checkpoint
- **WHEN** a run died some steps after its last checkpoint and is continued
- **THEN** the log keeps no lines from the lost steps, so every step appears once

#### Scenario: Something changed
- **WHEN** the config, model, tokenizer or token files differ from the checkpoint's
- **THEN** continuing is refused naming what changed; save and validation intervals may change

#### Scenario: Unreadable checkpoint
- **WHEN** the newest checkpoint cannot be read
- **THEN** the command fails naming it, and does not silently use an older one

#### Scenario: Already running
- **WHEN** the same run is started while it is already running
- **THEN** the second start is refused

#### Scenario: Old checkpoints
- **WHEN** a checkpoint is saved
- **THEN** only the newest two and the milestones remain

### Requirement: Trustworthy numbers
The logged loss SHALL be the average cross-entropy per token over the step's whole batch. The run
SHALL stop without saving when the loss or gradient is not a number, or when the smoothed loss
climbs well above its lowest.

#### Scenario: Loss checked by hand
- **WHEN** the same batch is scored separately with the same weights
- **THEN** the result equals the logged loss

#### Scenario: Splitting the batch
- **WHEN** a step's batch is split into several smaller ones to fit in memory
- **THEN** the logged loss and the update are those of the whole batch

#### Scenario: Loss goes bad
- **WHEN** the loss is not a number or climbs well above its lowest
- **THEN** the run stops with an error naming the step, and earlier checkpoints stay

### Requirement: Validation per source
The run SHALL score held-out text of each source at the start, at the configured interval and at the
end, plus one general English score that combines the general sources by their shares.

#### Scenario: Separate scores
- **WHEN** validation runs
- **THEN** the log and the screen show general English, D&D, 5etools and Cosmere losses separately

### Requirement: Run log
Every step's loss, learning rate, gradient size, speed and GPU memory, and every validation, SHALL be
written as one JSON line in the run folder.

#### Scenario: Log is readable while training
- **WHEN** a step finishes
- **THEN** its line is in the log file at once

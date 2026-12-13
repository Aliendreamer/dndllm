## ADDED Requirements

### Requirement: Start from a trained model
A training config MAY name a checkpoint of an earlier run to start from. A new run SHALL then
begin with that checkpoint's model weights and with a fresh optimizer, learning-rate schedule and
step count. The starting checkpoint SHALL be part of what a continued run must match.

#### Scenario: Weights only
- **WHEN** a run with a starting checkpoint begins
- **THEN** its model equals the checkpoint's model before the first step, its first validation scores that model, and its step count, learning rate and optimizer start as in a run from random weights

#### Scenario: Different model or tokenizer
- **WHEN** the starting checkpoint was trained with another model shape or another tokenizer
- **THEN** the run is refused before training, naming what differs

#### Scenario: Missing or unreadable checkpoint
- **WHEN** the starting checkpoint does not exist or cannot be read
- **THEN** the run is refused before training, naming the file

#### Scenario: Continued run
- **WHEN** a run that started from a checkpoint is stopped and continued
- **THEN** it continues from its own newest checkpoint, with the same losses as a run that never stopped

#### Scenario: Starting checkpoint changed
- **WHEN** a run is continued with a different starting checkpoint in its config
- **THEN** continuing is refused, naming the starting checkpoint

### Requirement: Readable curves
With an MLflow server in the config, a run SHALL also show a smoothed training loss and copies of
the training and held-out loss curves that leave out the first steps, so later progress is not
flattened by the early drop. They SHALL be computed only from the run log's numbers.

#### Scenario: Smoothed loss
- **WHEN** a training step's numbers are sent
- **THEN** MLflow also gets that step's average training loss over the last 100 steps (fewer at the start)

#### Scenario: Curves without the early drop
- **WHEN** numbers from step 500 or later are sent
- **THEN** MLflow also gets copies of the training loss, the smoothed loss and each held-out loss under separate names; numbers before step 500 have no copies

#### Scenario: Same curve after a restart
- **WHEN** training stops and continues, or MLflow was down and catches up
- **THEN** the smoothed loss of every step is the same as if nothing had stopped

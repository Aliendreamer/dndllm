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
Every step's loss, learning rate, gradient size, speed, GPU memory and hours left, every validation,
and all sample text SHALL be written as JSON lines in the run folder, each with its time.

#### Scenario: Log is readable while training
- **WHEN** a step finishes
- **THEN** its line is in the log file at once

### Requirement: Run shown in MLflow
With an MLflow server in the config, a training run SHALL appear as one MLflow run holding its
config, losses, held-out losses, speed, GPU memory, hours left and sample text. Training SHALL NOT
stop, wait or change its result because of MLflow. These settings may change between sessions.

#### Scenario: Watching a run
- **WHEN** training is running
- **THEN** a finished step's numbers are in MLflow within a minute

#### Scenario: MLflow is down
- **WHEN** MLflow cannot be reached
- **THEN** training goes on, says so once, and sends the missing numbers when MLflow is back

#### Scenario: Down until the end
- **WHEN** a run finished without MLflow and the same command is run again
- **THEN** the missing numbers are sent and nothing is trained

#### Scenario: Stopped and continued
- **WHEN** a run is continued, also after a crash
- **THEN** it goes on in the same MLflow run, and every step appears once

#### Scenario: Started over
- **WHEN** a run starts again from step 0
- **THEN** it gets a new MLflow run

#### Scenario: No server configured
- **WHEN** the config names no MLflow server
- **THEN** nothing is sent

### Requirement: Sample text
At every validation the model SHALL continue the configured prompts. The same weights SHALL give the
same text, and sampling SHALL NOT change the trained weights.

#### Scenario: Reading samples
- **WHEN** validation runs
- **THEN** the run log holds each prompt with its continuation, and MLflow a text file for that step

#### Scenario: No prompts
- **WHEN** the config has no prompts
- **THEN** no text is made

### Requirement: Start from a trained model
A training config MAY name a checkpoint of an earlier run to start from. A new run SHALL then
begin with that checkpoint's model weights and with a fresh optimizer, learning-rate schedule and
step count. The starting checkpoint SHALL be part of what a continued run must match. The starting
checkpoint's model MAY differ from the run's in context length and rotary base only: neither changes
the weights.

#### Scenario: Weights only
- **WHEN** a run with a starting checkpoint begins
- **THEN** its model equals the checkpoint's model before the first step, its first validation scores that model, and its step count, learning rate and optimizer start as in a run from random weights

#### Scenario: Different model or tokenizer
- **WHEN** the starting checkpoint was trained with another model shape (vocabulary, layers, width, heads or feed-forward width) or another tokenizer
- **THEN** the run is refused before training, naming what differs

#### Scenario: Longer context
- **WHEN** the starting checkpoint's model has the run's shape but another context length or rotary base
- **THEN** the run starts from its weights, and the start report names the old and new context length and rotary base

#### Scenario: Missing or unreadable checkpoint
- **WHEN** the starting checkpoint does not exist or cannot be read
- **THEN** the run is refused before training, naming the file

#### Scenario: Continued run
- **WHEN** a run that started from a checkpoint is stopped and continued
- **THEN** it continues from its own newest checkpoint, with the same losses as a run that never stopped

#### Scenario: Starting checkpoint changed
- **WHEN** a run is continued with a different starting checkpoint in its config
- **THEN** continuing is refused, naming the starting checkpoint

#### Scenario: Checkpoints from before the rotary base setting
- **WHEN** a checkpoint saved before the rotary base was a setting is used to start from, continued, quizzed or loaded into Ollama
- **THEN** it is taken as having the base 10,000, and a run of it continues as before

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

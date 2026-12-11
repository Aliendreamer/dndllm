# pretraining Specification

## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Run log
Every step's loss, learning rate, gradient size, speed, GPU memory and hours left, every validation,
and all sample text SHALL be written as JSON lines in the run folder, each with its time.

#### Scenario: Log is readable while training
- **WHEN** a step finishes
- **THEN** its line is in the log file at once

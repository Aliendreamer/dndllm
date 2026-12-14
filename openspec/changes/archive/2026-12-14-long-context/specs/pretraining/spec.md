## MODIFIED Requirements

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

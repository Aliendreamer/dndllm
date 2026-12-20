## ADDED Requirements

### Requirement: Kinds read more often
A config MAY name kinds of tool conversations and how many times each of their training
conversations is read per pass. Held-out conversations SHALL never be repeated. A kind that the
conversations file does not have, or a count that is not a whole number of at least 1, SHALL be
refused before training.

#### Scenario: Rules twice
- **WHEN** a config asks for rules conversations twice
- **THEN** each pass holds every rules conversation for training twice and every other one once

#### Scenario: Held-out conversations
- **WHEN** a repeated kind has held-out conversations
- **THEN** each is scored once

#### Scenario: Unknown kind
- **WHEN** a config repeats a kind that no conversation has
- **THEN** the run is refused before training, naming the kind

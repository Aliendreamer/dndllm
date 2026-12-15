## MODIFIED Requirements

### Requirement: Pairs in the training config
A training config MAY name a pairs file and the share of each step's windows filled with its
conversations, and MAY name a tool conversations file and its share; the shares together SHALL be
at most 1, and the rest of the step SHALL be general and game text in the configured shares. An
invalid pairs or conversations setting SHALL be refused before training, naming the field.

#### Scenario: Pairs share
- **WHEN** a config names a pairs file with a share of 0.8
- **THEN** 80% of the windows of every block of steps hold conversations and 20% hold text, the text split by the general and game shares as in a run without pairs

#### Scenario: Pairs and tool conversations
- **WHEN** a config names tool conversations with a share of 0.5 and pairs with a share of 0.3
- **THEN** 50% of the windows hold tool conversations, 30% pairs and 20% text

#### Scenario: Shares above 1
- **WHEN** the pairs and tool conversations shares add up to more than 1
- **THEN** the run is refused before training, naming both settings

#### Scenario: Invalid pairs setting
- **WHEN** the pairs share is outside 0 to 1, the pairs file does not exist, or the file has no training pairs
- **THEN** the run is refused before training, naming the setting

#### Scenario: Run without pairs
- **WHEN** a config names no pairs file and no tool conversations
- **THEN** the run reads and scores exactly what it read and scored before this change

## ADDED Requirements

### Requirement: Loss on every assistant turn
In a tool conversation every assistant turn from the first tool call on, tool calls and final
answer alike, and its end-of-turn marker SHALL count in the loss; the system turn, the user turns,
the tool results and an assistant turn the app wrote before the first tool call SHALL NOT.
Only conversations of the training set SHALL be trained on.

#### Scenario: Tool results do not count
- **WHEN** the model's predictions for a tool result change while those for the assistant turns stay the same
- **THEN** the step's loss does not change

#### Scenario: The app's own question
- **WHEN** the app asked which book is meant before the model's first tool call
- **THEN** that assistant turn is in the window but does not count in the loss

#### Scenario: Different hold-outs
- **WHEN** a run's pairs and tool conversations hold out different documents
- **THEN** the run is refused before training

#### Scenario: Held-out conversations
- **WHEN** a conversations file holds held-out conversations
- **THEN** none of them is in any training window

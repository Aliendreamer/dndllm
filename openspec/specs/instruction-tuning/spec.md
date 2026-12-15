# instruction-tuning Specification

## Purpose
Teach a trained model to answer questions: train it on question-and-answer pairs in a chat format,
mixed with ordinary text, counting only the answers in the loss, and show how well it answers
pairs it never trained on.

## Requirements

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

### Requirement: Quiz pairs are never trained on
Training SHALL refuse a pairs file that holds any pair marked as a test (quiz) pair.

#### Scenario: Quiz file named
- **WHEN** the config's pairs file holds a pair whose set is `quiz`
- **THEN** the run is refused before training, naming the file

### Requirement: Chat format
Each pair SHALL become one conversation in the tokenizer's chat format: a system turn naming the
pair's game system and edition, a user turn with the question and an assistant turn with the
answer, each closed by the end-of-turn marker, followed by the end-of-text token.

#### Scenario: A D&D 2024 pair
- **WHEN** a pair with system `D&D 5e`, edition `2024`, a question and an answer is turned into a conversation
- **THEN** the conversation's system turn names D&D 5e 2024, its user turn holds the question and its assistant turn the answer

#### Scenario: A pair for both editions
- **WHEN** a pair's edition is `both`
- **THEN** its system turn names D&D 5e 2014 and 2024

### Requirement: Answer-only loss
Only the tokens of the assistant's answer and its end-of-turn marker SHALL count in the loss of a
conversation; every token of a text window SHALL count. Each window's loss SHALL be the average
over its counted tokens, and the logged loss the average over the step's windows, so the pairs
share is also their share of the step's loss.

#### Scenario: Question tokens do not count
- **WHEN** the model's predictions for the system turn and the question of a conversation change while those for the answer stay the same
- **THEN** the step's loss does not change

#### Scenario: Windows weigh equally
- **WHEN** a step's batch holds windows with different numbers of counted tokens
- **THEN** the logged loss equals the average, over the windows, of each window's average loss per counted token

### Requirement: Packed conversations
Conversations SHALL be placed whole, one after another, into the model's context windows; no
conversation SHALL be split over two windows. A conversation longer than a window SHALL be left
out and counted in the run's start report.

#### Scenario: Window full
- **WHEN** the next conversation does not fit in the rest of a window
- **THEN** it starts the next window, and the rest of the current window is filled with tokens that do not count in the loss

#### Scenario: Conversation too long
- **WHEN** a pair's conversation is longer than the context window
- **THEN** it is not trained on, and the start report gives the number left out

### Requirement: Every pair read equally often
Within the pairs, every conversation SHALL be read once before any is read again, in an order
worked out from the seed, so a continued run reads exactly what an uninterrupted one would.

#### Scenario: Continued run
- **WHEN** a run with pairs is stopped and continued
- **THEN** it gives the same losses as a run that never stopped

### Requirement: Pairs file is part of the run
The pairs file's content and the pairs settings SHALL be part of what a continued run must match.

#### Scenario: Pairs file changed
- **WHEN** a run with pairs is continued after the pairs file was rewritten with different pairs
- **THEN** continuing is refused, naming the pairs file

### Requirement: Held-out pairs
The pairs of a fixed, seeded share of the pairs file's documents SHALL be left out of training. At
the start, at every validation and at the end, the run SHALL score them, counting answer tokens
only, besides the held-out text of each source.

#### Scenario: Held-out documents
- **WHEN** the config holds out 2% of the documents
- **THEN** 2% of the documents (rounded), the same ones in every run with the same seed and pairs file, have all their pairs scored and none trained on, whichever documents the document builds held out themselves

#### Scenario: Twin pairs of other documents
- **WHEN** a training document has a pair with the same question and answer as a held-out pair, ignoring case and spacing
- **THEN** that pair is not trained on, and the start report gives how many pairs were left out this way

#### Scenario: No held-out documents
- **WHEN** the hold-out share and the pairs file leave no document held out
- **THEN** the run is refused before training, naming `pairs_holdout`

#### Scenario: Scores
- **WHEN** a run with pairs validates
- **THEN** the run log, the console and MLflow show the held-out pairs score next to the held-out text scores

### Requirement: Answer samples
At every validation the model SHALL answer, greedily, each configured question and a fixed few
held-out pairs, in the chat format with their system and edition; the answers, with the expected
answer of each held-out pair, SHALL go to the run log, the console and MLflow. The same weights
SHALL give the same answers, and answering SHALL NOT change the weights.

#### Scenario: Answer sample
- **WHEN** a run with pairs validates
- **THEN** each configured question's answer, up to the end-of-turn marker or the configured length, is shown with its question

#### Scenario: Held-out pair sample
- **WHEN** a run with pairs validates
- **THEN** the same held-out pairs as at the previous validation are answered, each shown with its question, the expected answer and the model's answer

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

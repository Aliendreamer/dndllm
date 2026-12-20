## ADDED Requirements

### Requirement: Strict answer score
An answer SHALL pass the strict score only when it passes the app's matching rule and, for a
question about a number or about one of a fixed list of words, the first such value it states is a
right one. Quotes, editions, page numbers and the thing's own name SHALL not count as values. An
answer about a made-up name SHALL pass only when its first two sentences say it was not found.

#### Scenario: Wrong value first
- **WHEN** an answer says a Strength score is 17 and then quotes the right 24
- **THEN** it passes the app's rule and fails the strict score

#### Scenario: Page number first
- **WHEN** an answer names an edition and a page before the right Armor Class
- **THEN** it passes

#### Scenario: Denied value
- **WHEN** an answer says a creature is not a beast but a monstrosity, and monstrosity is right
- **THEN** it passes

#### Scenario: Not found, said too late
- **WHEN** an answer about a made-up name gives a value and says only at the end that the name is not listed
- **THEN** it fails

### Requirement: Conversations not worth learning from
The build command SHALL leave out of the training set, and count, every passed conversation whose
answer fails the strict score or whose first tool does not fit its kind of question. Held-out
conversations SHALL stay.

#### Scenario: Rules question begun with an entity search
- **WHEN** a rules question for training was begun with `search_entities`
- **THEN** it is left out of the training set and counted

#### Scenario: Held out
- **WHEN** the same happens in a held-out conversation
- **THEN** it stays in the held-out set

### Requirement: Questions for choosing and admitting
The question command SHALL write a third set, after the first two and without changing them: rules
questions from rule texts not asked before, made-up names that no book has, and pairs of look-alike
questions that need different tools. About 20% of each kind SHALL be held out, the two questions of
a pair together and made-up names with the same invented word together. A topic that an earlier set
asked about SHALL stay in the same set, training or held out.

#### Scenario: Earlier sets unchanged
- **WHEN** the third set is added to the settings
- **THEN** batches 1 to 14 are byte for byte the same

#### Scenario: A made-up name that exists
- **WHEN** a name put together from the name parts is the name of something in a book
- **THEN** it is not asked about

#### Scenario: Look-alike pair
- **WHEN** a pair asks for a shop price and a crafting cost of the same item
- **THEN** each question passes only with the tool meant for it, the crafting question states the price, and both are in the same set

## MODIFIED Requirements

### Requirement: Training conversations
The build command SHALL turn every passed case with a matching recording into one conversation:
the chat call whose first user message is the case's prompt and whose reply is the answer the
report scored, with that call's request messages and its reply. It SHALL drop conversations longer than the
model's context, keep the questions' held-out marks and kinds, and report how many were recorded,
matched, passed (also per kind of question), too long, left out and kept per set.

#### Scenario: Failed case left out
- **WHEN** Ministral's answer to a case failed the app's check
- **THEN** no conversation is built from it

#### Scenario: Recording without a case
- **WHEN** a recording's question matches no case in the reports
- **THEN** it is ignored and counted

#### Scenario: Too long
- **WHEN** a rendered conversation is longer than 8,192 tokens
- **THEN** it is left out and counted as too long

#### Scenario: Held-out marks kept
- **WHEN** a passed case's question was marked held out
- **THEN** its conversation is in the held-out set

### Requirement: Held-out tool check
The tool check SHALL score held-out conversations with greedy answering: whether the model's first
turn is a tool call whose JSON parses, whether it names the tool of the first recorded call,
whether it names a tool that fits the kind of question, and whether its answer, given Ministral's
tool results, passes the strict answer score.

#### Scenario: Same tool
- **WHEN** the model writes a `<tool_call>` with valid JSON naming the tool of the first recorded call
- **THEN** it counts as a valid tool call and as the same tool

#### Scenario: Broken JSON
- **WHEN** the model's tool call does not parse as JSON
- **THEN** it counts as neither a valid call nor the same tool

#### Scenario: Answer facts
- **WHEN** the model's answer holds all of the case's answer facts and passes the strict answer score
- **THEN** the answer passes

#### Scenario: Another tool that fits
- **WHEN** Ministral began a rules question with an entity search and the model begins it with `ask_rules`
- **THEN** it counts as the right tool and not as the same tool

### Requirement: When the tool check runs
The check SHALL run on some held-out conversations at each validation of a run with conversations,
drawn from all kinds of question in turn, and on all of them on its own for a checkpoint. A checkpoint's
own check SHALL also give the scores per first tool and per kind of question, and how many answers
pass by the app's rule alone.

#### Scenario: Scores per tool
- **WHEN** a checkpoint is checked
- **THEN** the report gives the same-tool and answer scores of the conversations that start with each tool

#### Scenario: Scores per kind
- **WHEN** a checkpoint is checked
- **THEN** the report gives the right-tool and answer scores of rules, crafting, list, look-alike, made-up and fact questions

#### Scenario: Checkpoint on its own
- **WHEN** the check is run for a checkpoint
- **THEN** the scores are shown, written to a report in the run folder and logged to MLflow

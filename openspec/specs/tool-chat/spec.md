# tool-chat Specification

## Purpose
Teach the model to choose the search tools of the DndMcpAICsharpFun app and to answer from what they
return: record Ministral's conversations in that app, build training conversations from the good
ones, and check the trained model on held-out ones.

## Requirements

### Requirement: Recording relay
The relay SHALL pass every request and response between the app and Ollama through unchanged,
streamed responses included, and SHALL record each chat call: the request as sent and the reply
assembled from the stream. The app's other calls (embeddings, model list, version) SHALL pass
through unrecorded, and any other call SHALL be refused without reaching Ollama.

#### Scenario: Chat call recorded
- **WHEN** the app sends a streamed chat request through the relay
- **THEN** the app receives the same bytes Ollama sent, and the recording holds the request body and the assembled reply with its content and tool calls

#### Scenario: Embedding call passes
- **WHEN** the app sends an embedding request through the relay
- **THEN** it reaches Ollama and its response reaches the app, and nothing is recorded

#### Scenario: Call the app does not make
- **WHEN** something asks the relay to delete or pull a model
- **THEN** it is refused and Ollama never sees it

#### Scenario: Ollama unreachable
- **WHEN** Ollama cannot be reached
- **THEN** the app receives an error response and nothing is recorded

### Requirement: Question batches
The question command SHALL write repeatable batches of questions in the app's eval case format,
built only from template pairs with expected facts (never quiz documents), asking each kind of
fact in several wordings, some naming the edition, plus questions about made-up names whose
expected answer says they are not found. Questions from documents held out from instruction tuning
SHALL be marked held out; all others are for training. No two questions SHALL share a prompt.

#### Scenario: Same seed, same batches
- **WHEN** the command runs twice with the same settings
- **THEN** the batch files are identical

#### Scenario: Never from quiz documents
- **WHEN** the batches are written
- **THEN** no question comes from a quiz document

#### Scenario: Held out with instruction tuning
- **WHEN** a question comes from a document held out from instruction tuning
- **THEN** it is marked held out, and every other question is marked for training

#### Scenario: Edition named
- **WHEN** a question asks for a 2024 fact
- **THEN** its prompt names the 2024 edition, because the app assumes 2014 otherwise

#### Scenario: Recorded batch
- **WHEN** the settings change after a batch was recorded and its questions would differ
- **THEN** nothing is written and the batch is named

#### Scenario: Unique prompts
- **WHEN** two wordings of different facts would give the same prompt
- **THEN** only one of them is written

#### Scenario: Valid cases
- **WHEN** a batch is written
- **THEN** every case has an id naming its source, a prompt, the expected tools and at least one answer fact with at least one variant

#### Scenario: Made-up names
- **WHEN** the batches are written
- **THEN** about 5% of the questions name things that do not exist, with "not found" phrasings as their answer facts

### Requirement: Questions for the other tools
The question command SHALL also write questions about rules, crafting and lists, and more about
made-up names, in batches after the first set and without changing it. Rules, crafting and list
questions SHALL pass only when the tool meant for them was used. Every fact of a rules question
SHALL appear in the rule text it names. About 10% of each kind SHALL be held out, all questions of
one rules topic together.

#### Scenario: First set unchanged
- **WHEN** the second set is added to the settings
- **THEN** the batches of the first set are byte for byte the same

#### Scenario: Right tool needed
- **WHEN** a crafting question is written
- **THEN** its only expected tool is `calculate_crafting`, and its facts are the gold and the time of the edition it names

#### Scenario: Fact not in the text
- **WHEN** a rules question expects a fact its rule text does not state, holds its own answer, or names a quiz document
- **THEN** nothing is written and the rule is named

#### Scenario: Lists
- **WHEN** a list question is answered
- **THEN** it passes only with names from each third of the list

### Requirement: Resumable recording
The recording script SHALL send each batch through the app's eval tool in full mode and save its
report, SHALL skip batches that already have a report, and SHALL refuse to start when the relay
cannot be reached.

#### Scenario: Resume after a stop
- **WHEN** the script is run again after batches 1 to 4 were recorded
- **THEN** it starts with batch 5

#### Scenario: Batch that went wrong
- **WHEN** more than a few questions of a batch fail for technical reasons, or the relay recorded nothing
- **THEN** its report is not kept, the script stops saying so, and the batch is asked again next time

#### Scenario: No relay
- **WHEN** the relay is not running
- **THEN** the script stops before sending any question, naming the relay address

### Requirement: Training conversations
The build command SHALL turn every passed case with a matching recording into one conversation:
the chat call whose first user message is the case's prompt and whose reply is the answer the
report scored, with that call's request messages and its reply. It SHALL drop conversations longer
than the model's context, keep the questions' held-out marks, and report how many were recorded,
matched, passed (also per kind of question), too long and kept per set.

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

### Requirement: Tool format
Conversations SHALL be rendered in the Qwen3 tool format with the tokenizer's chat markers and no
thinking block: one system turn holding the request's system messages in order and then the tool
definitions sent with that request, each tool call as a `<tool_call>` block with a JSON object of
name and arguments, tool results in a user turn as `<tool_response>` blocks, any user message the
app adds after them as its own user turn, every turn closed by the end-of-turn marker.

#### Scenario: One tool call and an answer
- **WHEN** a conversation has a question, one tool call, its result and an answer
- **THEN** the text holds the system turn with the tools, the user turn, an assistant turn with one `<tool_call>` block, a user turn with one `<tool_response>` block, and an assistant turn with the answer

#### Scenario: Several system messages
- **WHEN** a request holds the persona and an edition note as separate system messages
- **THEN** both are in the one system turn, in order, before the tool definitions

#### Scenario: The app's closing message
- **WHEN** the app adds a user message after the tool results
- **THEN** it follows the tool results' user turn as a user turn of its own

#### Scenario: Two results in a row
- **WHEN** two tool results follow each other
- **THEN** they are in one user turn, in order

### Requirement: Held-out tool check
The tool check SHALL score held-out conversations with greedy answering: whether the model's first
turn is a tool call whose JSON parses, whether it names the tool of the first recorded call, and
whether its answer, given Ministral's tool results, holds every one of the case's answer facts.

#### Scenario: Same tool
- **WHEN** the model writes a `<tool_call>` with valid JSON naming the tool of the first recorded call
- **THEN** it counts as a valid tool call and as the same tool

#### Scenario: Broken JSON
- **WHEN** the model's tool call does not parse as JSON
- **THEN** it counts as neither a valid call nor the same tool

#### Scenario: Answer facts
- **WHEN** the model's answer holds all of the case's answer facts
- **THEN** the answer passes

### Requirement: When the tool check runs
The check SHALL run on some held-out conversations at each validation of a run with conversations,
drawn from all first tools in turn, and on all of them on its own for a checkpoint. A checkpoint's
own check SHALL also give the scores per first tool.

#### Scenario: Scores per tool
- **WHEN** a checkpoint is checked
- **THEN** the report gives the same-tool and answer scores of the conversations that start with each tool

#### Scenario: Checkpoint on its own
- **WHEN** the check is run for a checkpoint
- **THEN** the scores are shown, written to a report in the run folder and logged to MLflow

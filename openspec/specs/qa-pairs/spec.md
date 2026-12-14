# qa-pairs Specification

## Purpose

Builds question-and-answer pairs from the D&D and Cosmere training documents, tagged with system,
edition and style, so instruction tuning can teach the model to answer from what the books say,
and a separate set of test questions measures what it learned from reading alone.

## Requirements

### Requirement: Sources and settings
The build SHALL read the training documents written by the D&D, Cosmere and 5etools builds, the
D&D canonical entity files, and the entry fields written by the 5etools build, without changing
them. Its settings (input folders, output folder, model address and name, pairs per token, minimum
and maximum pairs per document, seed) SHALL come from a config file. An unknown setting or an
invalid value SHALL stop the build before anything is written, with an error naming the setting.

#### Scenario: Invalid config is rejected
- **WHEN** the config has an unknown key, or a maximum below the minimum
- **THEN** the build stops with an error naming the key and writes nothing

#### Scenario: Missing document build
- **WHEN** a configured document folder has no documents
- **THEN** the build stops with an error telling the user to run that document build first

#### Scenario: 5etools documents are read
- **WHEN** the 5etools build has written its documents
- **THEN** its training and quiz documents are read after the D&D and Cosmere documents, and its
  validation documents are not read

#### Scenario: 5etools entry fields are read
- **WHEN** the 5etools build has written entry fields
- **THEN** each 5etools entry document is read with its fields, and section documents have none

### Requirement: Hold-out sets are respected
Validation documents SHALL get no pairs. Quiz documents SHALL get pairs, written only to a test
file kept apart from the training pairs. A pair SHALL never be in both files.

#### Scenario: Validation documents are skipped
- **WHEN** a document's hold-out set is validation
- **THEN** no pair is made from it, by template or by model

#### Scenario: Quiz pairs are test-only
- **WHEN** a document's hold-out set is quiz
- **THEN** its pairs are written to the test file and none to the training file

### Requirement: Template pairs for stat facts
For every D&D entity with structured fields of a supported type (Monster, Spell, Magic Item, God,
Race, Weapon, Armor, Feat, Background, Item, Trap), and for every 5etools entry document with its
fields, the build SHALL make one pair per filled supported field. The answer SHALL be a full
sentence naming the entity and the value. The wording SHALL be picked from several per field by a
fixed seed, so a rebuild gives the same pairs. A template pair SHALL be kept only if its value
appears in the document text; otherwise it is dropped and counted.

#### Scenario: A monster's armor class
- **WHEN** a monster entity has an armor class field of 19 and its document text shows that value
- **THEN** a pair asks for its armor class and the answer is a sentence stating 19

#### Scenario: A 5etools monster's armor class
- **WHEN** a 5etools adventure monster's document has an armor class field of 15 and its text
  shows "Armor Class 15"
- **THEN** a template pair asks for its armor class and the answer states 15

#### Scenario: A value missing from the text is dropped
- **WHEN** a field's value does not appear in the entity's document text
- **THEN** no pair is made for that field and the drop is counted

#### Scenario: Stable wording
- **WHEN** the build runs twice on the same documents and seed
- **THEN** the template pairs are identical

### Requirement: Model-written pairs
For every training and quiz document of each input, the build SHALL ask the configured local
model for pairs. The number asked for SHALL be one per configured number of tokens of the
document, at least the configured minimum and at most the configured maximum. For each pair the
model SHALL return the question, the answer and the supporting sentence copied word for word from
the document. Document text SHALL be sent only to the configured local model address and, when
tracing is configured, the configured local MLflow server, never to a cloud service.

#### Scenario: Pairs scale with length
- **WHEN** a document has about 600 tokens and the setting is one pair per 150 tokens, 1 to 6
- **THEN** the model is asked for 4 pairs

#### Scenario: Unreadable model output
- **WHEN** the model's reply is not the expected structure
- **THEN** the document's pairs are dropped and counted, and the build continues

#### Scenario: 5etools documents get model pairs only
- **WHEN** a 5etools document is processed
- **THEN** the model is asked for its pairs, and no template pairs are made for it

### Requirement: Question shapes
Each model pair SHALL be asked for in a named question shape, drawn from the document text alone
by fixed shares, so the same document always gets the same shapes. Documents of adventure books
SHALL get the adventure shapes: a plain question, a location, a situation, or running the
adventure. They SHALL be given the adventure's title, and every question SHALL contain it. Other
documents SHALL get the player shapes: a plain question, a player's own character, a situation, or
whether something is allowed.

#### Scenario: Question shapes follow fixed shares
- **WHEN** shapes are drawn for many documents that are not from an adventure book
- **THEN** each shape's share is within 3 points of its target (50, 25, 15 and 10 percent), and
  the same text always gets the same shapes

#### Scenario: Adventure shapes follow fixed shares
- **WHEN** shapes are drawn for many documents from adventure books
- **THEN** each adventure shape's share is within 3 points of its target (40, 20, 20 and 20
  percent), and the same text always gets the same shapes

#### Scenario: Adventure questions name the adventure
- **WHEN** a document from Curse of Strahd is sent to the model
- **THEN** the prompt gives the title "Curse of Strahd" and asks for it in every question

#### Scenario: A new adventure prompt leaves other replies valid
- **WHEN** the adventure prompt's wording changes
- **THEN** only documents from adventure books are sent to the model again

### Requirement: Quote-backed check
A model-written pair SHALL be kept only if its supporting sentence appears in the document text,
every number, dice expression and area label (such as "K20") in its question appears in the text,
and every number, dice expression and capitalised name in its answer appears in the text. A
number written in words in the answer SHALL count as found when the text has it in words or in
digits.
A pair from an adventure book SHALL be kept only if its question contains the adventure's title,
ignoring case. Whitespace, quote characters and markup asterisks SHALL NOT affect the comparison.
A pair with an empty question or answer SHALL be dropped. Each drop SHALL be counted by reason.

#### Scenario: Invented quote
- **WHEN** a pair's supporting sentence is not in the document
- **THEN** the pair is dropped and counted as a missing quote

#### Scenario: Shortened quote
- **WHEN** a supporting sentence is shortened with "..." and every piece of at least four words is
  in the document
- **THEN** the quote counts as found

#### Scenario: Invented number
- **WHEN** an answer states a number or dice expression that the document does not contain
- **THEN** the pair is dropped and counted as an unsupported fact

#### Scenario: Counted number in words
- **WHEN** an answer says "Eleven monks sleep here" and the document only says there are twelve
  beds
- **THEN** the pair is dropped and counted as an unsupported fact

#### Scenario: Number written out in words
- **WHEN** an answer says "twenty-five gold pieces" and the document says "25 gp"
- **THEN** the number counts as found

#### Scenario: Invented number in the question
- **WHEN** a question gives the asker's character a score or roll that the document does not
  contain
- **THEN** the pair is dropped and counted as an invented number in the question

#### Scenario: Invented area label in the question
- **WHEN** a question asks about "area K21" and the document has no area K21
- **THEN** the pair is dropped and counted as an invented number in the question

#### Scenario: Adventure question without the title
- **WHEN** a pair from a Curse of Strahd document asks "Who rules Vallaki?"
- **THEN** the pair is dropped and counted as a question without the adventure's title

### Requirement: Pair records
Every kept pair SHALL carry its question, answer, supporting quote (empty for template pairs),
source document id, system, edition, setting, book, book kind, origin (`template` or `llm`), style
(`stat` for template pairs, `explain` for model-written pairs) and a stable pair id. Identical
questions from the same document SHALL be stored once.

#### Scenario: Tags follow the document
- **WHEN** a pair is made from a D&D 2024 document of the Player's Handbook
- **THEN** the pair's system, edition and book match that document

#### Scenario: Book kind follows the document
- **WHEN** a pair is made from a 5etools adventure document
- **THEN** the pair's book kind is adventure

### Requirement: Resumable generation
The model output for each document SHALL be stored as soon as it is received, keyed by the
document text, the prompt version, the model name and its request options. Output that is cut off
or not the expected structure SHALL NOT be stored. A server error or timeout SHALL be retried
before the build stops. A rerun SHALL reuse the stored output and
send only documents without it. A stopped run SHALL keep all stored output, and the output files
SHALL be written only when the run completes.

#### Scenario: Rerun after a stop
- **WHEN** a run is stopped after some documents and started again
- **THEN** the documents already answered are not sent to the model again

#### Scenario: A new prompt or model asks again
- **WHEN** the prompt version or the model name changes
- **THEN** every document is sent to the model again

#### Scenario: Broken output is asked for again
- **WHEN** the model's reply for a document is cut off or not the expected structure
- **THEN** it is counted as a bad reply, and the next run sends that document again

#### Scenario: Model unreachable
- **WHEN** the model address still does not answer after the retries
- **THEN** the build stops with an error naming the address, and stored output is kept

### Requirement: Pilot run
A pilot command SHALL generate pairs for a fixed, seeded sample of documents covering every input
and several document types, write them in a readable file with each document's text next to its
kept and dropped pairs, and report the generation speed and an estimate of the full run's time.
It SHALL also sample one named input only. The pilot's model output SHALL be stored the same way,
so the full run reuses it.

#### Scenario: Pilot sample
- **WHEN** the pilot runs with a sample of 50
- **THEN** it covers 50 documents from every input and prints pairs kept, pairs dropped by reason,
  tokens per second and the estimated full-run time

#### Scenario: Pilot of the 5etools documents
- **WHEN** the pilot runs with a sample of 50 for the 5etools input only
- **THEN** it covers 30 adventure documents and 20 other 5etools documents, from many different
  books, and no D&D or Cosmere documents

### Requirement: Build report
The build SHALL print pairs per system, book kind, book, origin, style and set (training or test),
template pairs by field, drops by reason, documents answered from storage and from the model, and
the generation speed.

#### Scenario: Report after a build
- **WHEN** a build completes
- **THEN** the report shows the counts above and where the files were written

### Requirement: Model calls are traced
When the config names an MLflow server and experiment, the build and the pilot SHALL record one
trace per document the model is asked about, with the document, the request, the reply, its token
counts and the kept and dropped pairs. Documents answered from stored replies SHALL NOT be traced.
Without those settings nothing SHALL be traced. A server that cannot be reached SHALL NOT stop a
run or change its pairs.

#### Scenario: A document is asked
- **WHEN** tracing is configured and the model is asked about a document
- **THEN** one trace shows the document, the model call under it and the check of the reply

#### Scenario: A stored reply
- **WHEN** a document's reply is already stored
- **THEN** no trace is recorded for it

#### Scenario: MLflow unreachable
- **WHEN** the MLflow server cannot be reached
- **THEN** the run finishes with the same pairs

#### Scenario: Half a setting
- **WHEN** the config names the server without the experiment, or the other way round
- **THEN** the build stops with an error naming both settings

### Requirement: Partial pairs without the model
A partial command SHALL write the training pairs available without asking the model: template
pairs of every training document, and model pairs of the training documents whose reply is already
stored, checked and tagged as in the full build. It SHALL write only its own partial file, never
the full build's training or test files, and SHALL report how many documents had a stored reply.

#### Scenario: Partial pairs
- **WHEN** the partial command runs with replies stored for some training documents
- **THEN** the partial file holds the template pairs of all training documents and the kept model pairs of those documents, each with the same fields and tags as in the full build

#### Scenario: No model is asked
- **WHEN** the partial command runs while the model server is unreachable
- **THEN** it completes, and no request is sent to the model

#### Scenario: Stored replies are left as they are
- **WHEN** the partial command runs for documents without a stored reply
- **THEN** nothing is added to the stored replies and no model call is traced

#### Scenario: Quiz documents
- **WHEN** the partial command runs
- **THEN** no pair of a quiz document is in the partial file, and no test file is written

#### Scenario: Full build files untouched
- **WHEN** the partial command runs where a full build's training and test files exist
- **THEN** those files are not changed

### Requirement: Expected facts of template pairs
Every template pair SHALL carry the facts its answer states, as groups of alternative strings, all
of which were found in the document; a model-written pair SHALL carry none.

#### Scenario: Template pair
- **WHEN** a template pair states a monster's Armor Class of 15
- **THEN** its expected facts hold one group whose alternatives include "15"

#### Scenario: Model-written pair
- **WHEN** a pair is model-written
- **THEN** its expected facts are empty

### Requirement: Partial quiz pairs
`dndllm qa partial` SHALL also write the template pairs of the quiz documents to
`quiz-partial.parquet`, without the model, and SHALL never write them to the training pairs.

#### Scenario: Partial quiz pairs
- **WHEN** `qa partial` runs
- **THEN** `quiz-partial.parquet` holds the template pairs of every quiz document with their expected facts, and `pairs-partial.parquet` holds none of them

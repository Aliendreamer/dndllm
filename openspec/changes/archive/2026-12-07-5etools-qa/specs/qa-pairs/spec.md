# Spec Delta

## MODIFIED Requirements

### Requirement: Sources and settings
The build SHALL read the training documents written by the D&D, Cosmere and 5etools builds, and
the D&D canonical entity files, without changing them. Its settings (input folders, output folder,
model address and name, pairs per token, minimum and maximum pairs per document, seed) SHALL come
from a config file. An unknown setting or an invalid value SHALL stop the build before anything is
written, with an error naming the setting.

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

### Requirement: Model-written pairs
For every training and quiz document of each input, the build SHALL ask the configured local
model for pairs. The number asked for SHALL be one per configured number of tokens of the
document, at least the configured minimum and at most the configured maximum. For each pair the
model SHALL return the question, the answer and the supporting sentence copied word for word from
the document. Document text SHALL be sent only to the configured local model address, never to a
cloud service.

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

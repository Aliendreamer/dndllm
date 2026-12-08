# Spec Delta

## MODIFIED Requirements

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

# Spec Delta

## ADDED Requirements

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

# Spec Delta

## ADDED Requirements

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

## MODIFIED Requirements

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


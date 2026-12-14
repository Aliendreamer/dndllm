# Spec Delta

## ADDED Requirements

### Requirement: Chat in Ollama
`dndllm model ollama-load <checkpoint>` SHALL export the checkpoint and create an Ollama model of a
given name with the chat format the model was trained on, the end-of-turn and end-of-text markers as
stop words, greedy sampling and a default system line, so Ollama's own chat talks to it. It SHALL
refuse to replace an existing model of that name unless told to.

#### Scenario: Load
- **WHEN** a stage 3 checkpoint is loaded as `dndllm`
- **THEN** asking it "What is the Armor Class of Owlbear?" through Ollama's chat gives the same answer as the quiz gives for the same question and system line

#### Scenario: Name taken
- **WHEN** a model of that name exists and replacing was not asked for
- **THEN** nothing is changed and the command says how to replace it

#### Scenario: Ollama not reachable
- **WHEN** nothing answers at the Ollama address
- **THEN** the command fails with the address and exits non-zero

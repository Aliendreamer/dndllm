# language-model Specification

## Purpose

Our own language model in the Qwen3 layout, sized by a config file, and its export to Ollama with
proof that Ollama runs it as our code does.

## Requirements

### Requirement: Model configured by file
The model's size SHALL come from a YAML config: vocabulary, context length, layers, width, heads and
feed-forward width, and optionally the rotary position base (10,000 when left out). An invalid value
SHALL be refused with an error naming the field.

#### Scenario: Proving-run size
- **WHEN** the model is built from the proving-run config
- **THEN** it has between 124 and 125 million parameters and a context of 2,048 tokens

#### Scenario: Width that does not divide into heads
- **WHEN** the config's width is not a multiple of its heads, or gives an odd width per head
- **THEN** loading the config fails naming the field

#### Scenario: Rotary base
- **WHEN** a config sets the rotary base
- **THEN** the model's positions turn by that base, and a config without it behaves exactly as before

#### Scenario: Invalid rotary base
- **WHEN** the rotary base is not a number above 1
- **THEN** loading the config fails naming the field

### Requirement: Qwen3 layout
The model SHALL compute the same function as the reference Qwen3 model with the same weights.

#### Scenario: Same weights, same output
- **WHEN** our model's weights are loaded into the reference Qwen3 model and both read the same tokens
- **THEN** their outputs agree to within rounding error

#### Scenario: No looking ahead
- **WHEN** a later token of the input changes
- **THEN** the outputs at earlier positions stay the same

#### Scenario: Input longer than the context
- **WHEN** the input has more tokens than the context length
- **THEN** the model refuses it with an error giving both numbers

### Requirement: Export to Ollama
A model and its tokenizer SHALL be exported to one GGUF file that Ollama imports with no other files.
A model whose vocabulary size differs from the tokenizer's SHALL be refused.

#### Scenario: File holds the whole model
- **WHEN** a model is exported
- **THEN** the file holds every weight with its values, the layout settings (including the context length and the rotary base of the model's config), the vocabulary, the merges and the special tokens

### Requirement: Ollama check
A command SHALL prove that Ollama runs an exported model as our code does: it trains a tiny model on
bundled public-domain text, imports it, and compares the reply and the token ids of prompt and reply
for several prompts, including dice notation and special characters. It SHALL delete the test model
afterwards, also after a failure, and SHALL never replace an existing model.

#### Scenario: Import works
- **WHEN** Ollama gives the same reply and token ids for every prompt
- **THEN** the command reports PASS and exits with code 0

#### Scenario: Import differs
- **WHEN** a reply or token id differs
- **THEN** the command reports FAIL with the prompt and both results, and exits non-zero

#### Scenario: Ollama not reachable
- **WHEN** nothing answers at the given address
- **THEN** the command fails with one line naming the address and no traceback

#### Scenario: Test name already taken
- **WHEN** Ollama already has a model with the test name
- **THEN** the command fails without changing or deleting it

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

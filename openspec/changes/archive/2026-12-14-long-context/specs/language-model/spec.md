## MODIFIED Requirements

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

### Requirement: Export to Ollama
A model and its tokenizer SHALL be exported to one GGUF file that Ollama imports with no other files.
A model whose vocabulary size differs from the tokenizer's SHALL be refused.

#### Scenario: File holds the whole model
- **WHEN** a model is exported
- **THEN** the file holds every weight with its values, the layout settings (including the context length and the rotary base of the model's config), the vocabulary, the merges and the special tokens

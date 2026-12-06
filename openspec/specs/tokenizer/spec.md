# tokenizer Specification

## Purpose

Trains the project's own tokenizer from the general corpus and the D&D and Cosmere documents, so
the model reads English and tabletop-RPG text compactly and stays exportable to GGUF for Ollama.

## Requirements

### Requirement: Configured tokenizer training
The tokenizer SHALL be trained from a config file that sets the vocabulary size, the sample size,
the share of each general source, the domain weight, the seed and the output folder. Changing any
of these is a config change, not a code change.

#### Scenario: Invalid config is rejected
- **WHEN** the config has an unknown field, a vocabulary size that does not fit in 16 bits, general shares that do not sum to 1, or a domain weight outside 0 to 0.5
- **THEN** training stops before reading any text, with an error naming the bad field

#### Scenario: Missing input data is reported
- **WHEN** a configured source has no training text on disk (corpus or documents not built)
- **THEN** training stops with an error naming the source and the command that builds it

### Requirement: Domain-weighted training sample
The training sample SHALL contain the general sources in their configured shares and D&D plus
Cosmere text making up the configured domain weight of the sample, repeating domain documents as
often as needed. The sample SHALL be the same for the same config and data.

#### Scenario: Domain share matches the weight
- **WHEN** the tokenizer is trained with domain weight 0.10
- **THEN** D&D and Cosmere text make up 10% (±1 point) of the sample's characters, and each general source is within 1 point of its configured share of the rest

#### Scenario: Zero weight uses no domain text
- **WHEN** the domain weight is 0
- **THEN** the sample contains no D&D or Cosmere text

#### Scenario: Same config, same tokenizer
- **WHEN** the tokenizer is trained twice from the same config and data
- **THEN** both runs produce identical tokenizer files

### Requirement: Validation text never trains the tokenizer
No document from any validation set SHALL appear in the tokenizer's training sample.

#### Scenario: Validation documents are excluded
- **WHEN** the sample is built
- **THEN** none of its documents comes from a corpus validation shard or a D&D or Cosmere validation file

### Requirement: GGUF-compatible splitting and encoding
The tokenizer SHALL be byte-level (every input is encodable, no unknown token), normalize text to
Unicode NFC, and split text before merging with Qwen2's pre-tokenizer rule unchanged, which puts
every digit in its own piece. Decoding encoded text SHALL return the NFC form of the input.

#### Scenario: Digits are split one by one
- **WHEN** the text "Roll 1d8+15, DC 15" is encoded
- **THEN** every digit is its own token, and no token holds two digits

#### Scenario: Any text round-trips
- **WHEN** any text (including emoji, accented letters and control characters) is encoded and then decoded
- **THEN** the result equals the NFC-normalized input and no token is an unknown-token marker

### Requirement: Reserved chat markers
The vocabulary SHALL reserve `<|endoftext|>`, `<|im_start|>` and `<|im_end|>` as special tokens
with fixed IDs at the start of the vocabulary. Each SHALL encode as exactly one token and never be
split or merged with nearby text.

#### Scenario: Markers are single tokens
- **WHEN** text containing `<|im_start|>user\nHi<|im_end|>` is encoded
- **THEN** each marker is exactly one token with its reserved ID

### Requirement: Saved tokenizer with fingerprint
Training SHALL save the tokenizer in Hugging Face format, with the files a GGUF converter needs,
plus a fingerprint computed from the tokenizer file and a record of the config and sample sizes
used. Saving SHALL be atomic: a failed run never leaves a partial tokenizer in the output folder.

#### Scenario: Output files are complete
- **WHEN** training finishes
- **THEN** the output folder holds the tokenizer file, its config files with the reserved markers, and a metadata file with the fingerprint, vocabulary size, domain weight, seed and sample character counts per source

#### Scenario: Interrupted training leaves no tokenizer
- **WHEN** training is interrupted before it finishes
- **THEN** the output folder holds no new tokenizer file

### Requirement: Domain weight comparison report
A report SHALL train one tokenizer per listed domain weight and show, for each, the tokens per word
on every validation set (each general source, D&D, Cosmere) and how each test term from a
configured list is split. The report SHALL not replace the saved tokenizer.

#### Scenario: Report compares weights
- **WHEN** the report runs with weights 0, 0.10 and 0.25
- **THEN** it prints one row per weight and validation set with tokens per word, and one row per test term and weight with its pieces, and the saved tokenizer is unchanged

# smoke-training Specification

## Purpose

A minimal end-to-end training run that proves the training path works on this
machine's GPU and in CPU tests, before any real model or data exists.

## Requirements

### Requirement: Self-contained smoke run
A smoke training command SHALL train a tiny transformer language model on a small text bundled with the code, needing no downloads, no source books and no external services.

#### Scenario: Offline run
- **WHEN** the smoke run starts with no network and no data folders present
- **THEN** it trains using only the bundled text

### Requirement: Loss goes down
The smoke run SHALL report the loss at the start and at the end, and SHALL pass only if the final validation loss is clearly lower than the initial loss (at least 30% lower).

#### Scenario: Successful GPU smoke run
- **WHEN** the smoke run completes on the GPU with default settings
- **THEN** it reports initial and final loss, the final loss is at least 30% lower, and it exits with code 0

#### Scenario: Training does not learn
- **WHEN** the final loss is not at least 30% below the initial loss
- **THEN** the smoke run reports FAIL with both numbers and exits non-zero

### Requirement: Uses the chosen GPU stack
On a GPU, the smoke run SHALL train with bf16 mixed precision, the built-in scaled dot-product attention and compilation enabled by default, and SHALL allow compilation to be switched off.

#### Scenario: Default GPU settings
- **WHEN** the smoke run starts on a GPU with default settings
- **THEN** it reports that bf16, scaled dot-product attention and compilation are active

#### Scenario: Compilation disabled
- **WHEN** the smoke run starts with compilation switched off
- **THEN** it trains without compilation and reports that

### Requirement: Fits the GPU and reports resources
The smoke run SHALL fit in 8 GB of VRAM, finish within five minutes on the target GPU, and report peak VRAM use and throughput in tokens per second.

#### Scenario: Resource report
- **WHEN** a GPU smoke run finishes
- **THEN** it prints peak VRAM in GB, tokens per second and total wall time

### Requirement: CPU mode for tests
The smoke run SHALL support a CPU mode at an even smaller size, used by the test suite, that completes in under 60 seconds.

#### Scenario: Test suite runs the smoke path on CPU
- **WHEN** the test suite runs without a GPU
- **THEN** a CPU smoke run trains briefly and the test asserts the loss decreased

### Requirement: Reproducible with a seed
The smoke run SHALL accept a seed, and runs with the same seed and settings on the same device SHALL report the same initial loss.

#### Scenario: Same seed, same start
- **WHEN** the CPU smoke run runs twice with the same seed
- **THEN** both runs report an identical initial loss

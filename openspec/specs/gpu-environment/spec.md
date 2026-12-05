# gpu-environment Specification

## Purpose

Verifies that this machine can train with the chosen stack (GPU, bf16, fast
attention, compilation) and explains clearly what is missing when it cannot.

## Requirements

### Requirement: Environment report
A GPU check command SHALL print the GPU name, VRAM, compute capability, driver-visible CUDA version, PyTorch version and PyTorch's CUDA build version.

#### Scenario: Report on the target machine
- **WHEN** the GPU check runs on the RTX 5070 Laptop machine
- **THEN** it prints the GPU name, about 8 GB VRAM, compute capability 12.0, and the PyTorch and CUDA versions

### Requirement: Capability checks with pass/fail
The GPU check SHALL test each capability the training stack relies on and report pass or fail for each: CUDA available, bf16 matmul, the Flash Attention backend of scaled dot-product attention, and a compiled forward and backward pass.

#### Scenario: All checks pass
- **WHEN** every capability works
- **THEN** each check is reported as PASS and the command exits with code 0

#### Scenario: A check fails
- **WHEN** any capability does not work (for example Flash Attention is unavailable)
- **THEN** that check is reported as FAIL with the underlying error message and a short hint, the remaining checks still run, and the command exits non-zero

### Requirement: No GPU present
The GPU check SHALL handle a machine or sandbox with no visible GPU without crashing.

#### Scenario: Run without GPU access
- **WHEN** the GPU check runs where CUDA is not available
- **THEN** it reports CUDA as FAIL with a hint (for example "GPU not visible: check driver or run outside the sandbox") and exits non-zero without a stack trace

### Requirement: Machine-readable result
The GPU check SHALL optionally write its results as JSON so later tooling (run logs, MLflow) can record the environment.

#### Scenario: JSON output requested
- **WHEN** the GPU check runs with the JSON output option
- **THEN** it writes one JSON object with the report fields and each check's status, and no other text on standard output

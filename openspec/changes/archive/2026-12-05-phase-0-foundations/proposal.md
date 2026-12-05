# Proposal

## Why

The repo has docs and decisions but no code. Before writing the tokenizer, the
model or the training loop, we need a working Python project and proof that the
RTX 5070 Laptop GPU (Blackwell, 8 GB, WSL2) actually trains with the stack we
chose (plain PyTorch, bf16, built-in Flash Attention, `torch.compile`). Newer
GPUs need specific PyTorch builds, and WSL2 adds its own quirks, so we find
those problems now on a toy model instead of during a multi-day run.

## What Changes

- New `uv`-managed Python 3.12 project with a `dndllm` package and the
  dependency set for Phase 0 (PyTorch built for CUDA 12.8+, numpy, pyyaml,
  pytest, ruff).
- A **GPU check** command that reports the GPU, its compute capability, CUDA
  and PyTorch versions, and verifies bf16, the Flash Attention backend of
  `scaled_dot_product_attention`, and `torch.compile`, with a clear pass/fail.
- A **smoke training run**: a tiny throwaway character-level transformer
  trained on a small built-in text for a few hundred steps on the GPU. It
  passes when the loss goes down by a clear margin. The same code runs on CPU
  in tests at an even tinier size.
- Quality gates: `uv run pytest` (CPU-only tests) and `uv run ruff check`.
- Repo layout prepared for later phases (`dndllm/`, `configs/`, `tests/`;
  `data/` and `runs/` already git-ignored).

Out of scope: tokenizer, real model (Qwen3 layout), data pipeline, MLflow,
Textual dashboard, GGUF export. Each is its own later change.

## Capabilities

### New Capabilities

- `project-tooling`: how the project is installed, run and checked (uv
  project, package layout, test and lint gates).
- `gpu-environment`: verifying that the machine can train with our stack
  (GPU, bf16, Flash Attention, `torch.compile`) and reporting why if not.
- `smoke-training`: a minimal end-to-end training run that proves the
  training path works on this machine (GPU) and in tests (CPU).

### Modified Capabilities

None (no existing specs).

## Impact

- New files: `pyproject.toml`, `uv.lock`, `.python-version`, `dndllm/`
  package, `tests/`, `configs/` (empty placeholder until later phases).
- New dependencies: torch (CUDA 12.8+ wheel index), numpy, pyyaml; dev:
  pytest, ruff.
- Downloads ~3 GB of PyTorch/CUDA wheels into the uv cache (`~/.cache/uv`).
- GPU commands may need to run outside the Claude sandbox (device access),
  with approval each time.
- No change to the other repos or to the source book folders.

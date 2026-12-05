# Notes: Phase 0 results (2026-12-05)

## Environment

- GPU: NVIDIA GeForce RTX 5070 Laptop GPU, 8.0 GB, compute capability 12.0 (`sm_120`).
- Driver supports CUDA 13.3. NVIDIA driver 610.62, WSL2.
- PyTorch 2.11.0+cu128 from the `pytorch-cu128` index (design D1). cu128 installed
  cleanly and supports `sm_120`, so no newer index was needed. Triton 3.6.0.
- Python 3.12.13, **uv-managed** (`python-preference = "only-managed"` in `pyproject.toml`).

## Surprise: torch.compile needed Python headers

The first `gpu-check` on the GPU failed only `torch_compile`, with
`Python.h: No such file or directory`. Triton builds a small C helper at first compile,
and the distro Python 3.12 has no headers unless `python3.12-dev` is installed.

Fix chosen (no sudo): use uv's own Python builds, which ship the headers, and recreate
`.venv` on them. The design's risk list predicted this, and the gpu-check hint pointed
at it.

Also, `torch._C._cuda_getDriverVersion` doesn't exist in torch 2.11, so the driver CUDA
version is now read from `libcuda` (`cuDriverGetVersion`) via ctypes.

## Task 2.4: `uv run dndllm gpu-check` (outside the sandbox)

```text
PASS  cuda             NVIDIA GeForce RTX 5070 Laptop GPU (sm_120)
PASS  bf16_matmul      relative error vs fp32 2.90e-03
PASS  flash_attention  flash backend ran, max diff vs math 7.81e-03
PASS  torch_compile    compiled forward+backward ok, max diff vs eager 1.49e-08
exit 0
```

Inside the Claude sandbox CUDA isn't visible (WSL2 `/dev/dxg` is hidden), so GPU commands
run outside it with approval.

## Task 3.5: `uv run dndllm smoke` (GPU preset: 10.8M params, 500 steps, seed 0)

| | compile on (default) | `--no-compile` |
|---|---|---|
| loss | 4.532 → 1.444 (32% of initial) | 4.532 → 1.443 (32%) |
| result | PASS | PASS |
| tokens/s (after 20 warm-up steps) | 309,585 | 266,444 |
| peak VRAM | 1.52 GB | 1.53 GB |
| wall time | 44.6 s (incl. ~15 s compile) | 32.2 s |

torch.compile gives about 16% more throughput at this size, and both runs fit easily
within the 5-minute and 8 GB limits.

## Task 4.2: gates

- CPU, in the sandbox: `uv run ruff check` clean; `uv run pytest` 40 passed, 2 GPU tests
  skipped with reason, about 12 s.
- GPU, outside the sandbox: `uv run pytest` 42 passed, 0 skipped, about 42 s.

# Design

## Context

- Empty code base; see proposal.md (Why). Stack decisions and their reasons
  are in the Serena memory `decisions/tech-stack` (Python 3.12 + uv, plain
  PyTorch, bf16, SDPA, `torch.compile`, YAML + dataclasses configs).
- Machine: RTX 5070 Laptop GPU (Blackwell, compute capability 12.0, 8 GB),
  NVIDIA driver 610.x, WSL2, 12 CPU threads, 64 GB RAM. uv 0.10.9 installed;
  no system Python packages are used.
- Blackwell needs PyTorch ≥ 2.7 built against CUDA ≥ 12.8. The default PyPI
  `torch` wheel may not target the right CUDA, so the CUDA wheel index must be
  explicit.
- On WSL2 the GPU is exposed through `/dev/dxg` and `/usr/lib/wsl/lib`, which
  the Claude Code sandbox may hide: GPU commands may have to run outside the
  sandbox with per-command approval.

## Goals / Non-Goals

**Goals:**

- A project layout and CLI shape that later phases extend instead of
  replace.
- Find GPU, driver, PyTorch-build and compile problems on a model that takes
  minutes, not days.

**Non-Goals:**

- The smoke model is **throwaway**. It is not the Qwen3-layout model
  (Phase 3) and nothing later imports it.
- No config files, logging framework, MLflow or dashboard yet. The smoke run
  takes plain CLI flags.

## Decisions

### D1. uv project with an explicit PyTorch CUDA index

`pyproject.toml` declares a `pytorch-cu128` index
(`https://download.pytorch.org/whl/cu128`, `explicit = true`) and routes only
`torch` to it via `[tool.uv.sources]`. Python is pinned with
`.python-version` = 3.12, and `uv.lock` is committed.

- Alternative: default PyPI torch. Rejected: the CUDA variant isn't
  guaranteed and may not include sm_120.
- Alternative: a newer index (cu129/cu130). Allowed if the driver supports it
  and cu128 has a problem. cu128 is the minimum that supports Blackwell, and
  driver 610 supports newer CUDA versions too. The builder picks the newest
  stable index that installs cleanly and records it.

### D2. `src/` layout, one CLI with subcommands

Package at `src/dndllm/`. One console entry point `dndllm` (stdlib
`argparse`) with subcommands, so later phases add `tokenize`, `train`,
`chat`, and so on:

```text
uv run dndllm gpu-check [--json]
uv run dndllm smoke [--device cuda|cpu] [--steps N] [--no-compile] [--seed S] [--out PATH]
```

- `src/` layout keeps tests from importing the working tree by accident.
- argparse over typer or click: no extra dependency, and it's enough here.

Proposed tree:

```text
pyproject.toml  uv.lock  .python-version
src/dndllm/
  __init__.py
  cli.py                 # argparse entry, dispatches subcommands
  env/gpu_check.py       # gpu-environment capability
  smoke/model.py         # tiny char-level transformer (throwaway)
  smoke/train.py         # smoke loop + pass/fail
  smoke/data/tiny.txt    # bundled public-domain text
tests/
  test_gpu_check.py      # CPU-safe parts + gpu-marked parts
  test_smoke.py          # CPU smoke, seed reproducibility
configs/.gitkeep
```

### D3. GPU check = independent probes

Each check is a small function returning `(status, detail, hint)`. One
failure doesn't stop the others. Probes:

1. CUDA available and device properties (name, VRAM, capability). Also
   checks that `sm_120` appears in `torch.cuda.get_arch_list()`.
2. bf16 matmul on the GPU, compared against fp32 within tolerance.
3. Flash Attention: run `scaled_dot_product_attention` in bf16 inside
   `torch.nn.attention.sdpa_kernel(SDPBackend.FLASH_ATTENTION)`, so it
   *must* use Flash or raise.
4. `torch.compile`: compile a tiny MLP, run forward + backward, and compare
   against eager.

Human output is a table. `--json` prints one object and nothing else (see
spec). Exit code 0 only if all checks pass.

### D4. Smoke model and data

- Character-level vocabulary built from the bundled text. No tokenizer is
  needed, and the tokenizer decision stays independent.
- Model: a minimal decoder (pre-norm RMSNorm, causal SDPA, GELU MLP, learned
  positions). It's deliberately simple and unrelated to the Qwen3 layout.
- Sizes: **GPU default** 6 layers, d=384, 6 heads, context 256, batch 64,
  500 steps, AdamW lr 1e-3 with warmup and cosine decay (~10M params,
  well under 1 GB VRAM). **CPU (tests)**: 2 layers, d=64, context 64,
  batch 16, ~150 steps.
- Pass rule: final validation loss ≤ 0.7 × initial loss. With a ~65-character
  vocabulary, the initial loss is ≈ ln(65) ≈ 4.2, so a working loop easily
  gets below 2.
- Throughput is measured after the first 20 steps, so compile warm-up
  doesn't distort tokens/s. Peak VRAM comes from
  `torch.cuda.max_memory_allocated`.
- Bundled text: ~300 KB of **public-domain** prose whose author died more
  than 70 years ago, so it's public domain everywhere, ideally fantasy (for
  example William Morris, *The Well at the World's End*, 1896, from Project
  Gutenberg, with the Gutenberg boilerplate removed). It's committed because
  it isn't copyrighted, and that keeps the smoke run offline.

### D5. Tests and gates

- pytest with a `gpu` marker. Tests marked `gpu` are skipped automatically
  when CUDA is unavailable, with the reason shown. The CPU smoke test and the
  seed reproducibility test always run.
- ruff (lint + import sorting) configured in `pyproject.toml`, line length
  100.
- Gates: `uv run pytest` and `uv run ruff check`.

### D6. Outputs

The smoke run prints to stdout. `--out` writes a JSON summary (losses,
throughput, VRAM, versions) under `runs/`, which is already git-ignored.
Nothing is written by default.

## Risks / Trade-offs

- [PyTorch wheel lacks sm_120 or mismatches the driver] → the GPU check
  reports the arch list and versions, and D1 allows switching to a newer
  CUDA index.
- [The sandbox hides `/dev/dxg` on WSL2, so CUDA looks unavailable] → the
  GPU check hint says so; GPU commands run outside the sandbox with approval
  (settings allow this).
- [`torch.compile` needs Triton and a C compiler; WSL2 may lack `gcc` or
  Python headers] → the compile probe reports the exact error; the fix is
  installing build tools (user step, needs sudo). The smoke run still works
  with `--no-compile`.
- [First compile is slow, about 1 minute] → excluded from the throughput
  numbers; the 5-minute budget covers it.
- [The throwaway smoke model gets reused by mistake] → it lives in
  `dndllm/smoke/` and is documented as throwaway; Phase 3 builds the real
  model separately.

## Open Questions

- Exact CUDA index (cu128 vs a newer one): settled at install time, by
  whichever installs cleanly and passes the GPU check.
- Which public-domain text to bundle: any text meeting D4's rule works.

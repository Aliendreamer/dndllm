# Tasks

## 1. Project scaffold

- [x] 1.1 Create `pyproject.toml` (name `dndllm`, Python 3.12, `src/` layout, console script `dndllm = dndllm.cli:main`), `.python-version` = 3.12, `src/dndllm/__init__.py`, `tests/`, `configs/.gitkeep`; verify `uv sync` creates `.venv` and `uv run python -c "import dndllm"` succeeds
- [x] 1.2 Add the explicit PyTorch CUDA index (`pytorch-cu128`, per design D1) with `torch` routed to it, plus `numpy`, `pyyaml`; dev group `pytest`, `ruff`; verify `uv sync` resolves, `uv.lock` is created, and `uv run python -c "import torch; print(torch.__version__, torch.version.cuda)"` shows CUDA ≥ 12.8
- [x] 1.3 Configure ruff (lint + isort, line length 100) and pytest (`gpu` marker auto-skipped when CUDA is unavailable, with reason) in `pyproject.toml`; verify `uv run ruff check` and `uv run pytest` both run clean on the empty package
- [x] 1.4 Add the `dndllm` argparse CLI skeleton with `gpu-check` and `smoke` subcommands (stubs that exit non-zero with "not implemented"); verify `uv run dndllm --help` lists both, and add a test asserting the help output

## 2. GPU check (spec: gpu-environment)

- [x] 2.1 Implement the environment report (GPU name, VRAM, capability, PyTorch version, CUDA build version, `sm_120` in arch list) and the no-GPU path (CUDA FAIL with sandbox/driver hint, no stack trace, non-zero exit); verify with a CPU test that forces "no CUDA" and asserts message and exit code
- [x] 2.2 Implement the independent probes (bf16 matmul vs fp32, forced Flash Attention SDPA in bf16, `torch.compile` forward+backward vs eager), each returning status/detail/hint, so one failure doesn't stop the others; verify with tests that inject a failing probe and assert FAIL + remaining probes run + non-zero exit
- [x] 2.3 Implement human table output and `--json` (one JSON object only on stdout); verify a test parses the JSON output and checks the fields and statuses
- [x] 2.4 Run `uv run dndllm gpu-check` on the RTX 5070 (outside the sandbox if `/dev/dxg` is hidden); verify all checks PASS and exit code 0, and record the output (versions, CUDA index used) in the change's notes. If a check fails, fix the environment (e.g. switch CUDA index per D1, or have the user install build tools) and re-run

## 3. Smoke training (spec: smoke-training)

- [x] 3.1 Add the bundled public-domain text `src/dndllm/smoke/data/tiny.txt` (~300 KB, author dead >70 years, Gutenberg boilerplate removed, source noted in a header comment or adjacent README line) and include it as package data; verify a test loads it via the package and builds a character vocabulary
- [x] 3.2 Implement the throwaway tiny model (pre-norm RMSNorm, causal SDPA, GELU MLP, learned positions; GPU and CPU size presets per design D4); verify a CPU test runs a forward pass with expected output shape and a backward pass without error
- [x] 3.3 Implement the smoke loop (seeded, train/val split, AdamW + warmup/cosine, bf16 autocast on GPU, `torch.compile` on by default with `--no-compile`, loss at start and end, PASS if final val loss ≤ 0.7 × initial, tokens/s measured after warm-up, peak VRAM, wall time); verify CPU tests: loss decreases and PASS, same seed gives identical initial loss, and a forced non-learning run (lr=0) reports FAIL with non-zero exit
- [x] 3.4 Implement `--out PATH` writing the JSON summary (losses, tokens/s, VRAM, versions, settings) under `runs/`; verify a test writes to a temp dir and checks the JSON, and that `git status` shows nothing new after a run writing to `runs/`
- [x] 3.5 Run `uv run dndllm smoke` on the RTX 5070 with default settings (compile on); verify PASS, under 5 minutes, under 8 GB peak VRAM, and that bf16/SDPA/compile are reported active. Also run once with `--no-compile` and record both results (loss, tokens/s, VRAM) in the change's notes

## 4. Docs and final gates

- [x] 4.1 Add a "Getting started" section to `README.md` (install with `uv sync`, `uv run dndllm gpu-check`, `uv run dndllm smoke`, running outside the sandbox on WSL2 if the GPU isn't visible, the gate commands); verify every documented command runs as written
- [x] 4.2 Run the full gates from a clean state: `uv run ruff check` and `uv run pytest` (on CPU in under 2 minutes, GPU tests skipped with reason when GPU is hidden), then `uv run pytest` outside the sandbox with GPU tests running; verify all pass

## Workflow follow-up

- Review the change (code review, `/simplify`) and get user approval and manual verification before archiving.
- Archive with `/openspec-archive-change` once approved, then commit with a conventional commit message.
- Update the Serena memory `decisions/tech-stack` with the CUDA index actually used and any surprises (WSL2 sandbox GPU access, compile prerequisites).

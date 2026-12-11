# Tech stack decisions (with options considered and why)

Decided one by one with the user on 2026-12-05. Convention: every decision records ALL options, their pros/cons, the choice, and why.

**Decisions can be renegotiated later.** When one is revisited, don't overwrite it: add a dated "Revised YYYY-MM-DD" line under it with the new choice and the reason (what we learned), keeping the original options and reasoning visible.

## 0. Language — Python 3.12 + uv
- Options: **Python + PyTorch** | C# + TorchSharp | C/CUDA (llm.c) | Rust (candle/burn) | JAX.
- Chosen: **Python**.
- Why: every ML tool, dataset, tokenizer and example (incl. Lyra) is Python; TorchSharp lags (no torch.compile, weak new-GPU support, no HF data tooling); llm.c too low-level to iterate; Rust training immature; JAX is TPU-oriented. C# may come in later only as a consumer of the finished model (via Ollama).

- **Revised 2026-12-05 (Phase 0 findings):** Python is **uv-managed** (`python-preference = "only-managed"`, 3.12.13), not the distro Python — the distro 3.12 lacks `Python.h`, which torch.compile/Triton need (alternative was `sudo apt install python3.12-dev`; user chose uv-managed, no sudo). PyTorch **2.11.0+cu128** (index `pytorch-cu128`) supports sm_120; driver supports CUDA 13.3. GPU commands must run **outside the Claude sandbox** (WSL2 hides `/dev/dxg`). Measured: torch.compile ≈ +16% tokens/s on the 10.8M smoke model (310k vs 266k tok/s).

## 0b. License — Apache-2.0 (+ NOTICE)
- Options: MIT | **Apache-2.0** | PolyForm Noncommercial (code) + custom "approval required" model license.
- Chosen: **Apache-2.0**, NOTICE says it does not cover D&D material or anything trained on it.
- Why: user first wanted restrictive/approval-based, then chose Apache. Note: a model trained on WotC books can't be commercially licensed anyway; only code or a model trained on licensed data (SRD 5.1/5.2 is CC-BY-4.0) could be.

## 1. Training code — plain PyTorch
- Options:
  - **A. Plain PyTorch** — own model, loop, checkpointing. + understand every line, tools hook anywhere, Lyra spirit. − more code, our own bugs.
  - B. PyTorch Lightning — + less boilerplate, resume/logging built in. − hides the loop, harder to customise dashboard.
  - C. Hugging Face Transformers + Trainer — + least code, easy export. − barely "our own model", opaque.
  - D. Fork nanoGPT/Lyra — + fastest start. − someone else's structure.
- Chosen: **A**. Why: goal is to build and understand our own model end to end, like Lyra.

## 2. Tokenizer — own byte-level BPE with HF `tokenizers`
- Options:
  - **A. HF `tokenizers` byte-level BPE** — + Rust-fast train/encode on 12 threads (matters for billions of tokens), never unknown chars, configurable pre-tokenization (split digits → clean "1d8", "+5", "DC 15"), modern standard, single tokenizer.json. − GGUF/llama.cpp export must reuse a known pre-tokenizer (GPT-2/Llama-3) or register ours; slightly less efficient on non-English (irrelevant).
  - B. SentencePiece — + proven (Llama 1/2, Gemma, likely Lyra), lossless whitespace, easy GGUF export, BPE or Unigram, byte fallback. − slower/RAM-hungry training, slower bulk encoding, fewer controls, older style.
  - C. Reuse GPT-2 / Llama-3 tokenizer — + zero work. − not ours, D&D names split badly, Llama-3's 128k vocab too big for small model.
- Chosen: **A** (target 32k vocab, digit splitting). Why: speed on our data volume + control over D&D notation; GGUF caveat is manageable.

## 3. Charts / run comparison — MLflow on the PCC local stack
- Options:
  - A. Own JSONL logs + TensorBoard — + local, free. − dated UI.
  - B. Weights & Biases — + best UI. − cloud: uploads metrics and sample text (copyrighted D&D text) → rejected.
  - **C. Self-hosted Aim or MLflow** — local. Aim: + built for training curves, fast, per-step text samples, light. − smaller/slower-moving project. MLflow: + industry standard, actively maintained, params/metrics/artifacts + model registry, server-based. − clunkier curve comparison, text samples as files, heavier (server + DB).
  - D. Existing Grafana/Prometheus (PCC) — + already running. − built for service metrics, weak at run comparison.
  - E. Fully own TUI + HTML reports — + all ours. − most work.
- Chosen: **C → MLflow**. Why: user already runs Postgres on the PersonalCommandCenter stack; MLflow is the standard and fits that infra. Placement: **MLflow service added to PersonalCommandCenter's docker-compose.yml** (PCC Postgres `mlflow` DB, Traefik `mlflow.pcc.localhost`); change lives in the PCC repo. Artifacts stay local. Reached only through Traefik, by the user's choice on 2026-12-11 (the alternative was a port for this machine only, which is more private as MLflow has no login). PCC's gpu-exporter + Grafana can complement for GPU metrics.

## 4. Live training view — MLflow directly (revised 2026-12-11; was Textual)
- Options: **A. Textual** (real TUI: panels, live charts, keys to pause/checkpoint/sample; − more to learn) | B. rich Live (simple, display only) | C. Web dashboard FastAPI + charts (pretty, phone-viewable; − whole web app) | D. none, just MLflow (− not live enough).
- First chosen: A (a Lyra-style live view with controls).
- **Revised 2026-12-11: D, MLflow directly.** Why: the user does not want a custom dashboard, and it is less work. "Not live enough" turned out fine: numbers arrive within about 10 seconds.
- How the numbers get there. Options: **A. a background thread copies the run log** (+ training never waits, missed numbers are sent later; − seconds of lag) | B. send from the training loop (+ simplest; − loses numbers while MLflow is down, can stall a step) | C. a separate command (− easy to forget). Chosen: **A**; the log `metrics.jsonl` stays the source of truth.
- Client package: `mlflow-skinny` (tracking + tracing), not `mlflow-tracing` (tracing only); they share a folder, so never both.

## 5. Training data storage — memmap shards, prepared with HF `datasets`
- Options:
  - **A. Pre-tokenized numpy memmap uint16 shards** — + fastest (GPU never waits), exact resume (shard+offset), reproducible order, tokenize once/reuse, offline during multi-day runs. − hours of upfront prep, ~2 bytes/token disk (~14 GB for 7B), re-tokenize if tokenizer changes.
  - B. Stream from HF during training — + no prep, no disk. − network drops/rate limits stall GPU, CPU tokenization slows training, unreliable resume, less reproducible, re-downloads every run.
  - C. HF `datasets` Arrow files — + easy inspect/filter/dedupe/mix, keeps text, offline after download. − Python overhead per step, more disk, packing needs extra code.
- Chosen: **A for training, with C as the prep helper** (`load_dataset` download+cache, `.filter`, `.map(num_proc=12)` tokenize → write shards). D&D books read with plain Python.
- Why: laptop multi-day runs need exact resume and no network dependency; `datasets` saves writing download/parquet/multiprocessing plumbing.
- Background the user asked about: general English text is needed because the model starts knowing nothing; our books are ~4M tokens ≈ 0.15% of the ~2.5B a 125M model needs → books alone = memorization. Corpus mix (FineWeb-Edu, Cosmopedia, Wikipedia, Project Gutenberg…) is an open decision for Phase 1.

## 6. Config — YAML + Python dataclasses
- Options: **A. YAML + dataclasses** (+ readable, typed, nothing new to learn) | B. Hydra (+ composition, CLI overrides, sweeps; − another tool, "magic") | C. plain Python config files nanoGPT-style (+ simplest; − untyped, messy).
- Chosen: **A**. Why: simple and typed; one file per run, logged to MLflow.

## 7. Running the finished model — own terminal chat + GGUF export for Ollama
- Options:
  - **A. Own terminal chat + GGUF export later** — + ours, and runs in Ollama (which DndMcpAICsharpFun already uses). − GGUF export constrains the architecture.
  - B. Own terminal chat only — + simplest. − can't plug into Ollama/other tools.
  - C. Gradio web UI — + a browser chat page in a few lines of Python, very easy way to test models. − extra dependency.
- Chosen: **A**. **Hard requirement: the model must be importable into Ollama** (GGUF via llama.cpp).
- Why: user wants to use the model in Ollama alongside the existing D&D app.
- Keep in mind: **Gradio** is a valued option for quick model testing in the browser — the user didn't know it existed and liked it; offer it when a testing UI is useful.
- Consequence for the model design: our architecture must map onto an architecture llama.cpp already supports. Plain **Llama layout** (RMSNorm, SwiGLU, RoPE, no biases, tied or untied embeddings) maps cleanly. Lyra's **QK-norm is not in the Llama layout**; if we want QK-norm, match the **Qwen3** layout (which has q_norm/k_norm and is supported by llama.cpp/Ollama). Tokenizer must use a pre-tokenizer llama.cpp recognises (see decision 2). Decide Llama vs Qwen3 layout when designing the model; verify the export round-trip early (Phase 0/3), not at the end.

## 8. Model layout — Qwen3-compatible (with QK-norm)
- Options:
  - A. **Llama layout** — RMSNorm, SwiGLU, RoPE, no biases. + simplest, cleanest GGUF/Ollama export. − no QK-norm.
  - B. **Qwen3 layout** — Llama-style plus **QK-norm** (RMSNorm on per-head queries and keys before the dot product). + training stability insurance: stops Q/K growth → huge attention scores → softmax saturating to 100/0/0 → stalled learning or loss spikes; allows a slightly higher LR; ~free compute; used by Lyra, Qwen3, Gemma 3, OLMo 2; llama.cpp/Ollama support the Qwen3 architecture. − slightly more to match exactly for export.
  - C. Custom Lyra-style layout — − not importable into Ollama → rejected (violates decision 7).
- Chosen: **B. Qwen3 layout**. Why: keep QK-norm's protection against loss spikes on multi-day laptop runs while staying importable into Ollama.
- Implication: our PyTorch model's parameter names/shapes and config must map 1:1 onto Qwen3 (HF `Qwen3ForCausalLM` → llama.cpp `convert_hf_to_gguf.py`). Prove a tiny model's export → Ollama round-trip early.

## 9. Cosmere timing — start D&D, rough Cosmere text for the tokenizer now
- Options:
  - A. D&D only now, Cosmere later — + fastest start. − tokenizer changes when Cosmere arrives → every model trained so far (incl. multi-day full run) must be retrained from scratch.
  - B. Fully extract Cosmere first — + clean from day one. − blocks all work on extraction.
  - **C. Start with D&D + quick rough PDF-to-text dump of the Cosmere books only for tokenizer training** — + tokenizer knows Cosmere vocab from day one, no blocking; proper Cosmere extraction later, before Stage 2 (can reuse PCC's MinerU service / DndMcpAICsharpFun BookExtractor). − a little throwaway extraction work.
- Chosen: **C**. Why: a model is tied to its tokenizer for life; the tokenizer only needs raw text, and Cosmere isn't needed in training until Stage 2.
- D&D needs no new extraction: reuse `DndMcpAICsharpFun/books/conversion-cache/*.json` (full text, MinerU/Marker) and `canonical/*.json` (18k entities) read-only; our pipeline does dedupe/cleanup. Check book coverage (some PDFs may lack a cache entry) in Phase 1.
- **"Duplicates" means only the SAME PDF extracted twice** (same file hash, MinerU + Marker): PHB 2014, MM 2014, DMG 2014, Tasha's. Keep one extraction per file hash. **2014 and 2024 editions of the core books are different books and BOTH are kept**, tagged by edition (PHB 2014 ea22df5f / PHB 2024 f2ea7336; DMG 2014 fb470671 / DMG 2024 f2f3ede1; MM 2014 6514c87c / MM 2025 40120493). Never dedupe across editions. Unmapped cache f0d8eda7 ("Legal Information", 239k words) is likely the SRD.

## Still to decide
- Phase 1: general corpus mix; 2014 vs 2024 edition handling; whether to add 5etools data; entity hold-out for honest quiz.

Revised 2026-12-05: the Phase 0 smoke test is now called **trial run** (`dndllm trial-run`,
package `dndllm/trial_run/`, spec `openspec/specs/trial-run/`), and the package moved out of
`src/` to `dndllm/` at the repo root (user's choice; imports unchanged).

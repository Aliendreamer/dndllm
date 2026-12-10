# Tasks

## 1. The model (spec: Model configured by file, Qwen3 layout)

- [x] 1.1 `ModelConfig`, its loader and `configs/model/small.yaml`. Verify with tests: the file loads
  and gives 124–125M parameters; bad values fail naming the field.
- [x] 1.2 The model with Hugging Face's parameter names (D1, D2). Verify with CPU tests: output equals
  the reference Qwen3's; no looking ahead; input over the context is refused.

## 2. Export (spec: Export to Ollama)

- [x] 2.1 `write_gguf` (D3). Verify with tests that read the file back: every weight's values, the
  settings, the vocabulary, merges and special tokens; a vocabulary mismatch is refused.

## 3. Ollama check (spec: Ollama check)

- [x] 3.1 The Ollama client and `dndllm model ollama-check` (D4, D5, D6). Verify with a fake Ollama
  server: pass, differing ids, unreachable, name taken, and deletion after a failure.
- [x] 3.2 Run it against the PCC Ollama. Record the result in `notes.md`.

## 4. Gates

- [x] 4.1 README section; `uv run ruff check`, `uv run ruff format --check dndllm`, `uv run pytest`
  and cspell on the changed files are green.

## Workflow follow-up

- Simplify pass, code review, user approval, then archive and commit

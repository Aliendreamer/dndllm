# Tasks

## 1. Expected facts and partial quiz pairs (spec qa-pairs)

- [x] 1.1 Template pairs carry `expected` (evidence groups their own answer passes and their question
  does not, JSON; D2) in the pair schema;
  model-written pairs `[]`. Verify tests: an AC pair holds "15"; an llm pair is empty.
- [x] 1.2 `qa partial` also writes `quiz-partial.parquet` (quiz documents' template pairs only).
  Verify tests: quiz pairs there, none in `pairs-partial.parquet`; real run counts (~5,800).
- [x] 1.3 Training still reads its columns only. Verify: `load_pairs` on the rewritten file, same
  pair counts as before (56,932 / 1,214).

## 2. Matching (spec model-quiz: Fact matching)

- [x] 2.1 `dndllm/quiz/match.py`: a port of `FactMatcher` (normalise, `re:`, digit edges). Verify
  tests copied from its behaviour: "17" not in "170", "d6" not in "d60", "dc 17" in "**DC: 17**",
  `re:` variant, dashes and quotes.

## 3. Quiz (spec model-quiz: Quiz scorecard)

- [x] 3.1 `configs/quiz.yaml` (quiz files, case files, spot-checks, answer tokens, seed, MLflow) and
  its loader with clear refusals. Verify config tests.
- [x] 3.2 Load a model from a checkpoint with the run's training config (D3b): refuse a different
  layout or tokenizer. Verify tiny-run tests (match, layout differs, tokenizer differs).
- [x] 3.3 Questions: quiz pairs (D5, `--limit` stratified sample), cases with their system line
  (D4), spot-checks. Verify tests for each, incl. the edition rule.
- [x] 3.4 Answer and score, totals per group; report JSON written atomically in `<run>/quiz/`.
  Verify a tiny-run test: same checkpoint twice → same report; the report holds every question.
- [x] 3.5 Console scorecard and start line (quiz file used, counts, estimate). Verify the output test.
- [x] 3.6 `dndllm quiz` CLI with refusals (not a checkpoint, missing quiz file naming `qa partial`,
  unreadable case file). Verify CLI tests.

## 4. MLflow (spec model-quiz: Scorecard in MLflow)

- [x] 4.1 One run per checkpoint in `dndllm-quiz`: params, metrics, report artifact; MLflow down →
  one warning. Verify tests with a fake tracker as in training.

## 5. Ollama chat (spec language-model: Chat in Ollama)

- [x] 5.1 `OllamaServer.create` takes template, system, stop and options (the check keeps its
  pass-through). Verify a test of the request body.
- [x] 5.2 `dndllm model ollama-load` (export, name check, `--replace`, `--system`). Verify CLI tests
  with a fake server.
- [x] 5.3 Live check (user's GPU/Ollama): load stage 3 as `dndllm`; the Owlbear answer in
  `ollama run dndllm` equals the quiz's. Verify by the user.

## 6. Docs and gates

- [x] 6.1 README (quiz, ollama-load, chatting), ROADMAP Phase 6. Verify by reading.
- [x] 6.2 `uv run ruff check`, `uv run pytest` green; `openspec validate --strict`.
- [x] 6.3 Dry run on the CPU with `--limit 50` on stage 3; real run by the user on the GPU.

## Workflow follow-up

- After the user approves: archive the change, commit.

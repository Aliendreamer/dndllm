# Design

## Context

- Stage 3 (`runs/instruct/`, chosen `step-000000180.pt`) answers in the template wording and stops at
  `<|im_end|>`. `dndllm/training/samples.py: answer()` is the greedy answering used in training.
- Template pairs (`dndllm/qa/templates.py`) come from entity facts; each `Fact` has `evidence`: groups
  of alternative strings, every group of which must be in the document text for the pair to be kept.
  Quiz documents (`holdout == quiz`, ~2% of documents) give about 5,800 template pairs, never trained on.
- DndMcpAICsharpFun `Tools/ModelEval/cases/{reference,crosscheck}.json`: 71 + 53 cases, each
  `{id, category, prompt, answerFacts: [{variants: [...]}], evidence: [entity ids], ...}`. Its
  `Full/FactMatcher.cs` (moved on 2026-12-14 to `Features/Eval/Runner/FactMatcher.cs`, same logic) passes an answer when every fact has a variant in it: text normalised
  (lowercase; whitespace, `,*_`:` removed; Unicode dashes to `-`, curly quotes to `'`), a variant
  starting `re:` is a regex on the normalised answer, otherwise a substring whose numeric ends are
  not glued to other digits (or to `digit/`). Its owner rule: `crosscheck` is for scores only.
- Ollama: `OllamaServer` in `dndllm/model/ollama_check.py` uploads a GGUF and creates a model with a
  pass-through template; `write_gguf` exports. The PCC Ollama URL is in `configs/qa.yaml`.

## Goals / Non-Goals

**Goals:** a repeatable scorecard per checkpoint that compares checkpoints and runs; the same
"passed" rule as DndMcpAICsharpFun; chat through Ollama with no chat code of ours.

**Non-Goals:** a terminal chat of our own; scoring through Ollama; an LLM judge; scoring the
model-written ("explain") pairs, which have no exact facts; tuning anything on `crosscheck`;
multi-turn training.

## Decisions

### D1. Score with our own code from a checkpoint (user's choice, approach B)
`dndllm quiz <checkpoint.pt>` builds the model from the checkpoint and answers with `answer()`. Any
checkpoint is one command, no export, no server. Ollama answering the same as our code is already
proven by `ollama-check`. Rejected: asking Ollama (A): each checkpoint would need exporting and
loading, and it shares the GPU with the app's Ministral.

### D2. Expected facts travel with the pair
Template pairs get a column `expected`: a JSON list of groups of alternatives, the fact's
`evidence`. A model answer passes when every group has an alternative in it, matched by D3. This
reuses what already proves the value is in the book, so a fact's alternatives (e.g. "15" or
"fifteen") are accepted in the answer too. Model-written pairs get `[]` and are not quiz-scored.
Some evidence groups only check the document (e.g. "concentration" for a duration, or the material
of a component), so `expected` keeps only the groups that the pair's own answer passes (by D3) and
its question does not; a pair left with none is not a quiz pair. So a model that gives the template
answer always passes, and the question never gives the answer away. (Builder check; my call.)
Rejected: recomputing facts from the sources at quiz time (needs every source loaded, and drifts if
sources change); exact answer match (the model may choose another of the template wordings).

### D3. One matcher, ported from FactMatcher
`dndllm/quiz/match.py` ports `FactMatcher` exactly (normalising, `re:` variants, the digit edges),
with tests copied from its behaviour. Both question kinds use it, so "passed" means the same in both
projects. Our `expected` alternatives are plain strings (no `re:`).

### D3b. Model and tokenizer of a checkpoint
A checkpoint holds weights and its run identity, not file paths. `dndllm quiz` and `ollama-load`
take the run's training config (`--config`, e.g. `configs/train/instruct.yaml`) for the model layout
and the tokenizer folder, and refuse when the checkpoint's identity differs from that config in the
model layout or the tokenizer fingerprint (other fields, such as the pairs file's hash, may differ:
the pairs file is rewritten by this change). The model's `context` bounds the prompt. (Builder check;
my call.)

### D4. The questions and their system line
- Our quiz: each pair's system line from its system and edition (`system_line`, as in training).
- DndMcpAICsharpFun cases: the edition comes from, in order: "2024" or "2014" in the prompt;
  else the evidence ids' book prefixes, by a table in `configs/quiz.yaml` (`phb24`, `mm24`, `dmg24`
  → 2024; every other book, `phb14`, `xge`, `mtf`, `ftd`, … → 2014, since those books are 2014-era);
  evidence of both editions, or no evidence → "D&D 5e 2014 and 2024". The prompt is sent as the user
  message unchanged. The `not-found` cases (2 per set, made-up names; passing means saying it does
  not exist) are scored like the others and also shown with the spot-checks. (Builder check; my
  call.)
- Spot-checks: listed in `configs/quiz.yaml` as (system, edition, question); shown, not scored.

### D5. The quiz set and its size
The quiz reads `data/qa/quiz.parquet` when it exists (the full build), else `quiz-partial.parquet`,
using only rows with a non-empty `expected`, and says which. `--limit N` scores a seeded sample of N
pairs (proportional per system/edition, at least one each) for a quick look; the cases are always
all scored; the full set is the score of record. Answer
budgets: `answer_tokens` 40 for the quiz pairs (one-sentence answers, as trained) and
`case_answer_tokens` 160 for the cases (several facts or a short explanation; a truncated answer
must not decide the score); both in the report. `answer()` gets a KV cache-free speed-up only if the
dry run shows it is needed: expected time on the GPU ~5,900 × ≤40 + 124 × ≤160 forward passes,
measured in the dry run and printed at the start with an estimate. (Builder check; my call.)

### D6. Scorecard output
- Console: overall and per system/edition and per question type (`field`) for our quiz; per set and
  category for the DndMcpAICsharpFun cases, with the app's target (90%) for reference; the
  spot-check answers.
- `quiz/<checkpoint-stem>.json` in the checkpoint's run folder: every question, expected, answer,
  passed; plus the totals and what was scored (quiz file sha256, case file sha256s, limit, seed).
  Written atomically. git-ignored (under `runs/`).
- MLflow: experiment `dndllm-quiz`, one run per scored checkpoint, named `<run>/<stem>`; params:
  checkpoint path and sha256, quiz file, limit; metrics: `quiz/overall`, `quiz/<system-edition>`,
  `quiz/field/<field>`, `cases/reference`, `cases/crosscheck`, `cases/<set>/<category>`; the JSON
  report as an artifact (text, no weights). MLflow down → warn and continue, as training does.

### D7. Ollama chat
`dndllm model ollama-load <checkpoint> [--name dndllm] [--system "D&D 5e 2024"] [--replace]`:
exports to `<run>/export/<stem>.gguf` (git-ignored), uploads, and creates the model with:
- template (ChatML, single turn, as trained):
  `{{ if .System }}<|im_start|>system\n{{ .System }}<|im_end|>\n{{ end }}<|im_start|>user\n{{ .Prompt }}<|im_end|>\n<|im_start|>assistant\n`
- `stop: ["<|im_end|>", "<|endoftext|>"]`, `temperature: 0` (as scored), `num_ctx` = model context;
- `system`: the default system line (change in chat with `/set system …`).
An existing model of that name is refused unless `--replace`. The user chats with
`ollama run <name>` in the Ollama container, or any UI on the PCC.

## Risks / Trade-offs

- [Numbers mostly wrong today] → expected; the score is the baseline later runs must beat.
- [Evidence alternatives too loose or too strict for answers] → the report keeps every answer, so
  odd passes and fails can be read; tests cover AC, HP, spell level, speed and a flag.
- [DndMcpAICsharpFun cases change] → their sha256 goes into the report and MLflow params; scores
  are only compared at equal hashes.
- [Ollama vs the quiz] → `ollama-check` proves equal outputs for plain text; for the chat check
  (task 5.3) the Owlbear answer should be equal word for word; a difference is reported, not fixed
  in this change.
- [Ollama single-turn template in a multi-turn chat] → later turns are rendered the same way;
  the model was trained single-turn, so long chats will drift. Accepted.
- [Quiz takes GPU time] → `--limit` for quick looks; the user starts full runs.

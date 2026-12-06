# Tasks

## 1. Config and sources (spec: Sources and settings; design D1, D2)

- [x] 1.1 Write `configs/qa.yaml` and `dndllm/qa/config.py`:
  - `dnd_config`, `cosmere_config`, `out_dir`, `ollama_url`, `model`, `keep_alive`, `seed`;
  - `tokens_per_pair`, `min_pairs`, `max_pairs`, `pilot_sample`;
  - unknown keys and invalid values (for example max below min) are rejected, naming the key.
  
  Verify: config tests pass for valid, unknown-key and invalid-value cases.
- [x] 1.2 Load the sources:
  - training and quiz documents from both document builds; validation documents are left out;
  - an id → fields map from the D&D canonical files, read through the D&D config;
  - an empty or missing document folder stops the build, saying which build to run;
  - a D&D document with no entity is counted.
  
  Verify: tests with synthetic parquet and canonical files in `tmp_path`.

## 2. Template pairs (spec: Template pairs for stat facts; design D3)

- [x] 2.1 Renderers for Monster fields: CR, AC, HP, size, type, alignment, speed, the six ability
  scores. Each returns the display value and the evidence, or `None` for an unknown shape. Verify:
  tests cover each field's known 5etools shapes and one unknown shape.
- [x] 2.2 Renderers for Spell fields: level (including cantrips), school, casting time, range,
  components, duration, ritual, concentration, classes. Verify: tests as in 2.1, with both the
  2014 and 2024 wordings in the evidence.
- [x] 2.3 Renderers for Magic Item, God, Race, Weapon, Armor, Feat, Background, Item and Trap
  fields. Verify: tests as in 2.1.
- [x] 2.4 Wordings and pair making:
  - several question and full-sentence answer forms per field, picked by seed and pair id;
  - one pair per filled field; list fields make one pair listing all values;
  - the evidence check against the document text drops and counts misses;
  - `style: stat`, `origin: template`.
  
  Verify: tests for a kept pair, a dropped pair (value not in text), stable wording across two
  runs, and the drop counts.

## 3. Model client and check (spec: Model-written pairs, Quote-backed check; design D4, D5, D8)

- [x] 3.1 Write a `QAClient` protocol and `OllamaClient`:
  - a `urllib` POST to `/api/chat` with the JSON-schema `format` and the options from D4;
  - an unreachable address raises an error naming the address;
  - it returns the raw reply text and the speed counts.
  
  Verify: tests against a tiny local HTTP stub started inside the test (no Ollama); unreachable
  address test.
- [x] 3.2 Write the prompt (`PROMPT_VERSION = 1`) and the pair count (`clamp(round(tokens / 150),
  1, 6)` from config). Verify: tests for the count at the edges, and that the prompt names the
  count and holds the document text.
- [x] 3.3 Write the quote-backed check:
  - normalisation (NFKC, quotes, dashes, whitespace);
  - quote containment;
  - number, dice and capitalised-name facts;
  - drop reasons `bad reply`, `empty`, `missing quote`, `unsupported fact`, `duplicate question`.
  
  Verify: a test per reason, a kept pair with curly-quote and line-break differences, and
  sentence-initial capitals that are not treated as names.

## 4. Cache, build and report (spec: Pair records, Hold-out sets, Resumable generation, Build report; design D6, D7)

- [x] 4.1 Write the reply cache (`data/qa/cache/replies.jsonl`):
  - append and flush per reply;
  - key = prompt version, model, pair count and document text;
  - a damaged line is skipped on load.
  
  Verify: tests for a resume after a simulated stop, a changed model or prompt asking again, and a
  damaged last line.
- [x] 4.2 Write `build_pairs`:
  - template pairs, then model pairs per document through the cache and the fake or real client;
  - the check;
  - pair records with ids and tags;
  - training pairs to `pairs.parquet` and quiz pairs to `quiz.parquet`, written atomically at the
    end; validation documents are never used.
  
  Verify: an end-to-end test with a fake client on synthetic D&D and Cosmere documents covers the
  tags, the file split, no validation pairs, a byte-identical rebuild from the cache, and a model
  error leaving the cache intact.
- [x] 4.3 Write the report: pairs per system, book, origin, style and set; template pairs by field;
  drops by reason; cached and asked documents; tokens per second. Verify: a report test on the
  fixture build.
- [x] 4.4 Write the pilot: a seeded sample stratified by system and type or chapter; `pilot.txt`
  with each document's text and its kept and dropped pairs; the speed and estimated full-run time.
  Verify: a pilot test with the fake client.
- [x] 4.5 Add the CLI commands `dndllm qa build` and `dndllm qa pilot [--sample N]`, plus a README
  section. Verify: CLI tests for success, a config error and an unreachable model (one `FAIL` line,
  exit 1).

## 5. Real data (with the user; GPU and Ollama)

- [x] 5.1 Template pairs on the real D&D documents (no GPU). Verify: the report's counts per field
  and drop reasons look right; read 30 template pairs across the types; tune renderers if needed.
- [x] 5.2 With the user: get a working Ollama address from WSL (Traefik route or another
  address), then run the pilot on 50 documents. Verify: the user reads `pilot.txt`; the speed and
  estimated full-run time are recorded; check rules are tuned if drops look wrong.
- [x] 5.3 Write `openspec/changes/qa-generation/notes.md` with the pilot numbers, the drop rates,
  the template counts and the observations. The full run is started by the user when the GPU is
  free; record its report in the notes when it finishes.
- [x] 5.4 Run the gates: `ruff check`, `ruff format --check` on the change's files, `pytest`,
  `cspell`, `openspec validate --strict`. Verify: all green, and `git status` shows no data.

## Workflow follow-up

- Simplify, code review, gates again, report to the user.
- After the user approves: archive the change, sync the `qa-pairs` spec, and commit.

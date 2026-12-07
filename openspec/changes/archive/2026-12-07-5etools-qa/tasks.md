# Tasks

## 1. Third input (spec: Sources and settings, Model-written pairs)

- [x] 1.1 Add the required `fivetools_config` to `QAConfig` and set it in `configs/qa.yaml`
  (D1). Verify with config tests: a valid config loads, and a missing or unknown key fails
  naming it.
- [x] 1.2 `load_sources` appends the 5etools training and quiz documents after D&D and Cosmere
  (D1). Verify with tests on fixture document folders:
  - order is D&D, Cosmere, 5etools;
  - no validation documents are read;
  - an empty 5etools folder fails with a hint naming `dndllm 5etools build`;
  - 5etools documents get no entity fields, so no template pairs.
- [x] 1.3 Update the `qa.yaml` comments and the README's Q&A section (inputs, run the 5etools
  build first) and add new words to `cspell.json`. Verify that cspell is clean on the changed
  files.

## 2. Adventure prompt and shapes (spec: Question shapes)

- [x] 2.1 Generalise shapes into named shape tables (`player`: the current one, unchanged;
  `adventure`: plain 40, location 20, situation 20, running 20) and make `reply_key` accept a
  string version (D2). Verify tests:
  - player shapes and the player prompt text are byte-identical to before;
  - a player reply key equals the old key for the same inputs;
  - adventure shares are within 3 points over many texts, and stable for the same text.
- [x] 2.2 Write the adventure system prompt with the title, its shapes and the changed rules
  (D3), version `"adventure-1"`. Choose the prompt by `book_kind == "adventure"`. Verify tests:
  - an adventure document's prompt contains its exact title and the adventure shapes;
  - a non-adventure 5etools document and a Cosmere core document get the player prompt;
  - the cache keys differ between the two prompts for the same text.

## 3. Title check and records (spec: Quote-backed check, Pair records, Build report)

- [x] 3.1 Add the optional title check to `check_reply` with the reason "question without the
  adventure's title" (D4), and pass the title for adventure documents only. Verify tests:
  - "Who rules Vallaki?" from a Curse of Strahd document is dropped with that reason;
  - "Who rules Vallaki in curse of strahd?" is kept (case ignored);
  - non-adventure documents are never checked for a title;
  - the existing check tests still pass.
- [x] 3.2 Add `book_kind` to `PAIR_SCHEMA` and to every record, and add a "by book kind" line to
  the build report (D5). Verify tests: template and model pairs carry the document's book kind,
  and the report test shows the new line and the new drop reason.

## 4. Pilot by input (spec: Pilot run)

- [x] 4.1 Split the default pilot sample over the inputs (`source`) instead of the systems, and
  add `--source <input>` to `dndllm qa pilot`, which samples one input. For 5etools that is 3/5
  adventure and 2/5 other documents, round-robin over books. Its estimate covers that input only
  (D6). Verify tests:
  - the default sample covers all three inputs;
  - `--source dnd_5etools` with 50 gives 30 adventure and 20 other documents from many books;
  - the estimate uses that input's tokens;
  - the CLI help lists `--source`, and an unknown input fails cleanly.

## 5. Gates and the real pilot

- [x] 5.1 Run the gates: `uv run ruff check`, `uv run ruff format --check dndllm`,
  `uv run pytest`. Verify they are all green and record the counts here. Green on 2026-12-07:
  ruff clean, 62 files formatted, 692 passed and 3 skipped (no GPU in the sandbox).
- [x] 5.2 Check `dndllm qa build`'s source loading on the real data without calling the model:
  `load_sources` counts per input and the prompt choice per book kind. Verify the counts match
  the documents (5etools: 16,136 adventure and 3,330 other) and record them in `notes.md`.
- [x] 5.3 After asking the user (it uses the shared PCC Ollama, a few minutes of GPU), run
  `dndllm qa pilot --source dnd_5etools` (outside the sandbox: it must reach the local Ollama).
  Record in `notes.md`:
  - kept and dropped pairs by reason, the title drops especially;
  - speed and the full-run estimate.

  Then show the user several adventure and book blocks from `pilot.txt` to read. Tune the
  adventure prompt (bumping its version) until the user is satisfied.

## Workflow follow-up

- Simplify pass, then code review (developer-flow), then user approval and a manual check
- Archive the change (update the `qa-pairs` spec) and commit
- Record the decisions and pilot numbers in `mem:decisions/phase-1-data` (decision 6 revisions)
- The full `dndllm qa build` run (about 50 GPU hours for all three inputs) only on the user's
  go-ahead, possibly after the judge experiment on the roadmap
- Later change: adventure-building pairs (after the judge experiment)

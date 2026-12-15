## 1. Data safety

- [x] 1.1 Add `data/toolchat/** filter=git-crypt diff=git-crypt` to `.gitattributes`. Verify: `git check-attr filter data/toolchat/x.jsonl` says git-crypt.

## 2. Tool format (D5)

- [x] 2.1 Test first: rendering tools and messages (one call and answer; several system messages; the app's closing user message; two results in a row; assistant text before a call; no think block) gives the exact expected text and a counted mask over assistant turns only (D6).
- [x] 2.2 Implement `dndllm/toolchat/render.py`; reuse the chat markers from `training/pairs.py`.

## 3. Recording relay (D1)

- [x] 3.1 Test first, against a fake upstream on a local port: a streamed chat call reaches the client byte for byte and is recorded with the assembled reply; an embedding call passes unrecorded; an unreachable upstream gives the client an error and records nothing.
- [x] 3.2 Implement `dndllm/toolchat/relay.py` and `dndllm toolchat relay`.
- [x] 3.3 Write `configs/toolchat/app-override.yml` (the app's `Ollama__BaseUrl` to the relay on the Docker host).

## 4. Question batches (D2)

- [x] 4.1 Test first: same seed same files; no quiz documents; stage-3-held-out documents marked held out (about 10%); unique prompts; toolDataFacts = answer facts; every case valid for the app's loader rules (id, prompt, expectedTools, non-empty answerFacts with non-blank variants); about 5% made-up names; several wordings per kind; some naming the edition.
- [x] 4.2 Implement `dndllm/toolchat/questions.py`, `configs/toolchat/questions.yaml` and `dndllm toolchat questions`.

## 5. Recording script (D3)

- [x] 5.1 Write `scripts/toolchat-record.sh`: relay reachable or stop; build the app's eval tool to a temporary folder; per batch without a report: copy in, run full mode, copy the report out; clean up the container folder.
- [x] 5.2 Dry check without the GPU: the script refuses with no relay; `bash -n` passes.

## 6. Building conversations (D4)

- [x] 6.1 Test first, with made-up recordings and reports: passed cases become conversations from the call whose prompt and reply match the report (retry and notes calls ignored); failed cases and unmatched recordings are left out and counted; too-long ones dropped and counted; held-out marks kept; counts report.
- [x] 6.2 Implement `dndllm/toolchat/build.py` and `dndllm toolchat build`.

## 7. Training input (D7)

- [x] 7.1 Test first: config fields `toolchat` and `toolchat_share` (shares above 1 refused, missing file refused, settings need the file); windows split 50/30/20; held-out conversations never in training windows; tool results do not count in the loss; a run without them unchanged (identity too).
- [x] 7.2 Implement in `training/config.py`, `training/pairs.py` and `training/loop.py`.
- [x] 7.3 Write `configs/train/toolchat.yaml`.

## 8. Held-out tool check (D8)

- [x] 8.1 Test first, with a stub model: valid call, same tool, broken JSON, answer facts; shown, logged (`toolchat/…`), report written.
- [x] 8.2 Implement `dndllm/toolchat/check.py`, the validation hook and `dndllm toolchat check`.

## 9. Docs and gates

- [x] 9.1 README: recording (relay, override, script, resume, stop), building, training, check. ROADMAP step 2.
- [x] 9.2 Gates: `uv run ruff check`, `uv run pytest`, `openspec validate tool-calls --strict`.

## 10. Runs (on the user's word)

- [x] 10.1 Record batch 1 (about 30 minutes), build, read the size report (tool definitions, how many fit 8,192). Decide before recording the rest.
- [x] 10.2 Record the remaining batches of the first set (2 to 10), build.
- [x] 10.3 Record the second set (batches 11 to 14, about 40 minutes), build; decide about the lists.
- [x] 10.4 Train `configs/train/toolchat.yaml`; run the check on the chosen checkpoint; back it up to `~/projects/dndllm-weights/toolchat/`.

## 11. The second set (B15, B16)

- [x] 11.1 Test first: first set unchanged; right tool per kind; facts in the rule text; crafting per edition; lists by thirds; hold-out per kind and topic; existing names refused.
- [x] 11.2 Implement `dndllm/toolchat/extra.py`, `configs/toolchat/extra.yaml`, `data/toolchat/rules.yaml`.
- [x] 11.3 Test first, then implement: pass rates per kind in the build report; scores per tool; validation sample over all tools; hold-out comparison skips questions of no document.

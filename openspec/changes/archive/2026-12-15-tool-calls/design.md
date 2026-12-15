# Design: tool calls and answering from results

## Context

- **The app's chat path** (DndMcpAICsharpFun, read only): `DndChatService` sends the persona
  (`Config/personas/companion.md`, about 450 tokens), the tool definitions and the messages to
  Ollama through OllamaSharp (`/api/chat`, streamed). Middleware around the model: edition pinning,
  a backstop that makes `get_entity` calls itself for named entities, answer-from-results.
  `Ollama__BaseUrl` (compose: `http://ollama:11434`) and `CHAT_MODEL`
  (`ministral-3-text:8b`) are settings; `ChatContextTokens` is 12,288 in the compose.
- **The app's eval tool:** full mode posts each case's prompt to `/admin/eval/turn` inside the app
  container (admin key read there, never leaves), records the tools called and their results, and
  scores the answer pass/fail with `FactMatcher` against `answerFacts`. `run-full.sh` builds it
  (`dotnet publish Tools/ModelEval`), copies a cases file into the container and runs
  `--mode full --manual <file>`. Case format: `id, category, prompt, expectedTools,
  toolDataFacts, answerFacts [{variants}], evidence`; `answerFacts` must be non-empty.
- **Sizes from past eval reports:** tool results plus answer were about 6,800 characters at the
  median, 10,700 at p90, 16,700 at most (capped). With persona and tool definitions most
  conversations should fit 8,192 tokens; the tool definitions' size is unknown until recorded.
- **Ours:** the long-context model (`runs/long/checkpoints/step-000001526.pt`, 8,192 tokens);
  stage 3's pairs input (`dndllm/training/pairs.py`: a conversation is token ids plus a counted
  mask, packed whole into windows); template pairs with expected facts
  (`data/qa/pairs-partial.parquet`); `fact_match` (the app's matching rule ported); tokenizer
  specials `<|endoftext|>`, `<|im_start|>`, `<|im_end|>` only.

## Goals / Non-goals

- Goal: the model calls the app's tools in a format Ollama can parse, and answers from their
  results, learned from Ministral's good conversations.
- Goal: a check of both without the app, on questions it never trained on.
- Non-goal: step 3 (Ollama template with tools, the app's eval on our model); questions without
  known facts; self-built conversations; more than 500 questions in this change.
- Anti-goal: training or recording anything from the app's 124 eval questions, or changing the app.

## Decisions

### D1. Recording relay, not app code
A small HTTP relay (`dndllm toolchat relay --listen HOST:PORT --to OLLAMA_URL --out DIR`) forwards
every request and response byte for byte, streaming included (Ollama's NDJSON), so the app behaves
exactly as without it. For `POST /api/chat` it also appends one JSON line to
`data/toolchat/raw/<date>.jsonl`: time, the request body as sent, and the reply assembled from the
stream (content, tool calls, done reason, Ollama's token counts). Other paths (embeddings) pass
through unrecorded. Python standard library only (threaded HTTP server, `http.client` upstream).
The app reaches it through a compose override in this repo (`configs/toolchat/app-override.yml`,
`Ollama__BaseUrl` to the relay on the Docker host); recording starts with the app recreated with
the override and ends with it recreated without.
Rejected: a recording option inside the app (code in the app), widening the eval reports
(not what the model saw, capped at 16,000 characters).

### D2. Questions: our template facts, many wordings
`dndllm toolchat questions` writes `data/toolchat/questions/batch-NNN.json` (10 × 50) in the app's
case format, from template pairs with expected facts, never quiz documents. For each pair's kind of question (AC, HP, CR, size, speed, spell
level, school, casting time, rarity, attunement, …) a list of our own wordings, plain and
player-style ("My party is fighting an owlbear, how hard is it to hit?"); the pair's own question
is one of them. About half of the edition-specific questions name the edition. About 5% ask about
made-up names, their `answerFacts` our own list of "not found" phrasings. `expectedTools` and
`toolDataFacts` as in B4, `evidence` is the source document (B9). Questions from the documents stage 3 holds out are
marked held out (B6); prompts are unique (B5). Seeded and repeatable; a question
id says its source pair. Never reads the app's case files.

### D3. Driving the recording with the app's eval tool
`scripts/toolchat-record.sh` does what the app's `run-full.sh` does for one cases file: builds
`../DndMcpAICsharpFun/Tools/ModelEval` into a temporary folder, copies a batch into the app
container, runs full mode (`--manual`, `--count 0`, one run, fixed seed, no baseline), and copies
the report to `data/toolchat/reports/batch-NNN.json`. A batch with a report is skipped, so the run
resumes after a stop. It checks the relay is reachable before starting. Rejected: a client of our
own for `/admin/eval/turn` (it would need the admin key outside the container, and could drift from
the path real chats take).

### D4. Building conversations
`dndllm toolchat build` matches each report case to the relay's recordings (B5). A conversation is
the final chat call of that turn: its request messages, which carry every earlier tool call and
result, plus its reply, the final answer. Kept only when the case passed. Each is
rendered (D5) and tokenized; over 8,192 tokens it is dropped and counted (no truncating). The
held-out set is the questions marked held out in D2 (B6). Output `data/toolchat/conversations.parquet`: `id`,
`question_id`, `set` (`train`/`val`), `tools` and `messages` (JSON as sent to Ollama), `facts` (the
case's answer facts), `tokens`. A report of counts: recorded, matched, passed, too long, per set.
Recordings without a matching case (someone chatting meanwhile) are ignored.

### D5. The tool format (Qwen3's, no new tokens)
One render function turns tools plus messages into text:
- system turn: the request's system messages in order, separated by a blank line (persona, notes,
  book choice, edition note), then Qwen3's tools block for the tools sent with that request (the
  edition-pinned versions as sent): `# Tools`, the
  instruction, `<tools>` with one JSON definition per line, `</tools>`, and the instruction to
  answer calls as `<tool_call>\n{"name": …, "arguments": …}\n</tool_call>`;
- assistant turns: their text, then one `<tool_call>` block per call;
- tool results: consecutive tool messages in one user turn, each wrapped in
  `<tool_response>\n…\n</tool_response>`;
- a user message the app adds after the results (answer-from-results: "Using only the tool
  results above, answer my question: …") is its own user turn: the app sends it to our model too;
- no `<think>` block anywhere: step 3's template must not ask for thinking (B3);
- tool-call arguments as compact JSON in the order Ollama sent them;
- every turn closed by `<|im_end|>`, the conversation by `<|endoftext|>`.
The tags stay plain text (no new special tokens, so the model's vocabulary and weights keep their
shape). Step 3's Ollama template must render exactly this; that is tested there.

### D6. What counts in the loss
Every assistant turn (tool calls and the final answer) and its end marker counts; the system turn,
user turns and tool results do not. Calls the app's backstop made itself appear as assistant turns
in the recorded history and count too: the model should learn to make the call the app would have
made. (Our call.)

### D7. Training input
The config gains `toolchat` (a conversations file) and `toolchat_share`, beside `pairs` and
`pairs_share`; the shares together at most 1, the rest text. Both inputs become the same packed
conversations (ids plus counted mask), drawn evenly as stage 3's are. Only `train` conversations
are trained on; the held-out ones are scored. A run without `toolchat` is unchanged.
`configs/train/toolchat.yaml`: from `runs/long/checkpoints/step-000001526.pt`, the 8,192 model,
toolchat 0.5, pairs 0.3, text 0.2, lr 1e-4, about 4 passes over the training conversations.

### D8. The held-out tool check
For each held-out conversation, with greedy answering:
- **tool call:** given the conversation up to its first assistant turn, does the model write a
  `<tool_call>` whose JSON parses, naming the tool of the first call in the recorded history
  (Ministral's or the backstop's, B2)?
- **answer:** given everything up to the final assistant turn (Ministral's tool results), does the
  answer hold every one of the case's facts (`fact_match`)?
Plus the held-out conversations' loss. Shown at each validation (`tool call x% | same tool y% |
answer z%`), logged as `toolchat/…` in MLflow, and by `dndllm toolchat check <checkpoint>` with a
report file in the run folder.

### D9. Data stays encrypted
`data/toolchat/**` gets a git-crypt rule before anything is written there: tool results and
reports hold book text. Committed encrypted like `data/qa`.

## Builder check (B1–B8)

A reviewer read the plan as its builder; each point is settled here (all our calls).

- **B1. Request shape.** The app sends several system messages (`DndChatService.cs:188-197`) and
  adds a user message after tool results (`AnswerFromResultsChatClient.cs`). Earlier calls and
  results are in the final request's messages; the reply is only the final answer. Rendered as in
  D5.
- **B2. App-made calls.** The backstop's calls are assistant turns in the history and are trained
  on (D6). The check's "same tool" compares with the first call in the recorded history, whoever
  made it: when the backstop made it, Ministral had not, and the model should do what the app had
  to. Several calls in one turn: the first is compared.
- **B3. No thinking.** Ministral writes none; the render has no `<think>`; step 3's Ollama template
  must not open one.
- **B4. Pass rule.** The app passes a case when a tool in `expectedTools` was called, its results
  hold `toolDataFacts` (when set) and the answer holds `answerFacts` (`Attribution.cs:41-72`).
  `expectedTools`: every lookup and search tool the app offers (read from the app's tool set when
  the questions are written, kept in `configs/toolchat/questions.yaml`), so no kind of question
  fails for a tool name. `toolDataFacts` = the answer facts, so a pass means the facts came from the
  tools, not from memory. Made-up names: `toolDataFacts` unset, `answerFacts` the "not found" list.
- **B5. Joining a recording to a case.** Prompts are unique (D2). A case's conversation is the
  recorded call whose first user message is the prompt and whose reply text equals the answer the
  report scored; other calls with that prompt (the app's retry, the notes writer) are ignored.
  One run per case.
- **B6. Held out.** Stage 3's pairs training holds out 2% of documents (`pairs.py`, salt
  `pairs-holdout:`). The held-out questions here are those from exactly those documents, so neither
  the pairs share nor the tool conversations ever train on their facts. The question writer makes
  sure about 10% of the questions come from them.
- **B7. Size rule after batch 1.** Go on with the other nine batches when at least 80% of batch 1's
  passed conversations fit 8,192 tokens; otherwise stop and decide (shorter tool results, or a
  longer context).
- **B8. No "no tool needed" examples.** Every kept conversation has a tool call, so the model may
  call a tool for small talk too. Fine for the app's D&D questions; noted for step 3.

## Found while building (B9–B17, our calls)

- **B9. Which book.** When a name is in several books with differing text, the app itself asks
  "which book?" before any model call, and the eval tool answers with the book the case's
  `evidence` names. So `evidence` holds the question's document id (D2 said empty). The app's
  question is then an assistant turn in the history the model never wrote: assistant turns count
  in the loss only from the first tool call on.
- **B10. Edition.** The app assumes 2014 when a question names no edition (`ChatEdition.cs`), so
  2024 questions always name it and 2014 ones a quarter of the time.
- **B11. Only the app's books** are asked about (the `data/dnd` documents): the 5etools-only
  adventure characters are not in its index. A training question is never about a name a held-out
  document has in another book.
- **B12. Scored text.** The report keeps 600 characters of the answer, including text said next to
  tool calls; the join compares exactly that.
- **B13. Answering needs a cache.** Reading a conversation of thousands of tokens again for every
  answered token would make a validation take about half an hour. `greedy_cached` keeps what was
  read; a test holds it to the uncached output. Measured: 45 ms a token, so a validation asks 12
  of the held-out conversations; `dndllm toolchat check` asks all of them.
- **B14. Same hold-out, checked.** Training refuses to start when the pairs and the tool
  conversations hold out different documents.
- **B15. A second set for the other tools** (after batch 1: 47 of 49 recorded calls were
  `search_entities`, and the one made-up name failed). Batches 11 to 14, 200 questions: 60 rules,
  50 crafting, 30 lists, 60 made-up names. Rules, crafting and lists pass only with the right
  tool. Rules questions are our own, with each fact checked against the rule text; crafting
  answers are computed (Xanathar's Guide for 2014, the 2024 books for 2024); a list answer must
  hold a name from each third of the list. 10% of each kind are held out, rules by topic. They
  belong to no document of the pairs (`docId` empty), so B14's comparison skips them. The first
  set does not change: batches 1 to 10 are byte for byte the same. The lists are all in batch 11
  and are dropped if few pass. Tools for a signed-in user (characters, campaigns) cannot be
  recorded this way.
- **B16. Scores per tool.** The check reports "same tool" and "answer" for each first tool, and
  the 12 conversations of a validation are drawn from all tools in turn.
- **B17. Recording is faster than thought:** 8 to 10 minutes a batch, not 30.
- **B18. What was recorded** (2026-12-15, 700 questions): 636 passed (91%): facts 457 of 475,
  made-up names 74 of 85, rules 53 of 60, crafting 34 of 50, lists 18 of 30. 22 were too long
  (mostly lists, kept only where they fit), so 614 conversations: 552 to train on, 62 held out.
  First tools in training: `search_entities` 466, `calculate_crafting` 32, `search_dnd` 28,
  `ask_rules` 17, others 9. Always answering `search_entities` would score 85% "same tool" on the
  held-out set, so judge the choice by the scores per tool. Crafting of named items mostly
  failed (Ministral guesses the price), and only 2 crafting and no list questions are held out
  after the losses.
- **B19. The run** (2026-12-15, 500 steps, about 50 minutes with checks, 6.2 GB). All 62
  held-out conversations, step 500 (step 250 in brackets): tool call 100% (100%), same tool 90%
  (90%), answer 79% (66%). Answers by kind at step 500: facts 45 of 50, crafting 2 of 2, rules 1
  of 6, made-up names 1 of 4. Same tool: `search_entities` 53 of 53, `calculate_crafting` 2 of 2,
  `ask_rules` 1 of 2, `search_dnd` 0 of 5: it tells crafting apart and little else. The answers
  were given Ministral's tool results, not those of the model's own calls. "Answer" is too kind:
  a fact found anywhere passes, and some passing answers say something else first (Bael's
  Strength "17", with STR 24 quoted below it). Held-out loss was lowest at step 250 (1.14, 1.25 at
  500), yet the answers were better at 500. Passkey fell from 72% to 56%.

## Risks

- **Tool definitions may be large.** If persona plus tools take several thousand tokens, fewer
  conversations fit 8,192. The first batch's build report shows the sizes; then decide (drop long
  ones, or extend context again) before recording all ten batches.
- **The app's eval tool is being moved into the app** (another session's `Features/Eval/`). The
  script depends on `Tools/ModelEval` building with `--manual`; if that goes away, the script must
  follow (or use the Admin > Eval tab's cases folder).
- **Pass rate:** if Ministral passes about 70% of our questions, about 350 conversations remain.
- **500 is small:** memorizing is held off by the mix and watched by the held-out check; the
  rule-built conversations are the next lever.
- **Ollama's tool parsing** depends on the template (step 3); the format here follows Qwen3's,
  which Ollama parses for Qwen3 models.

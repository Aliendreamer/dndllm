# Design

## Context

See proposal.md (Why). The decisions are in the Serena memory `decisions/phase-1-data`: decision 5
(hold-outs) and decision 6 with its 2026-12-06 revisions (scope, model, quote-backed check, pairs
per document, templates with styles).

What exists, measured on 2026-12-06:

- **Documents:** D&D has 14,835 training and quiz documents (Lore 8,398, Monster 1,792, Rule
  1,105, Spell 916, Magic Item 845, …; median 216 tokens). Cosmere has 4,357 (median 265, longest
  4,272). Both are parquet files with the same columns, including `holdout` and `est_tokens`.
- **Structured fields:** a D&D document's `id` is its canonical entity's id. The fields are in
  the canonical files listed by `configs/dnd.yaml`, in 5etools-style shapes:
  - CR is a string or an object, AC is a list of numbers or objects, speed is an object keyed by
    movement type, and size and alignment are letter codes;
  - a spell's casting time is a list of `{number, unit}`, and its range, components and duration
    are objects.
- **Fill rates:** for example, Monster `cr` 2,333 of 2,531, Spell `level` 954 of 1,236, God
  `domains` 460 of 467. Lore and Rule only carry free text.
- **Model:** `ministral-3-text:8b` (5.2 GB) runs in the PCC Ollama container
  `personalcommandcenter-ollama-1` on the one 8 GB GPU, with one parallel slot. Traefik answered
  "Bad Gateway" for `http://ollama.pcc.localhost` while the container was up.
- **Sandbox:** sandboxed commands here cannot reach local servers. Pilot and build runs against
  the real Ollama are started by the user (`! uv run dndllm qa ...`) or run with explicit approval.

## Goals / Non-Goals

**Goals:**

- Pairs that are right by construction or by check. A wrong stat answer is the worst failure.
- A full run that can stop and restart without losing GPU work.
- Offline tests: a fake model client and synthetic documents. No test needs Ollama or the books.

**Non-Goals:**

- How pairs are put into prompts (chat template, persona line for `style: stat`): instruction
  tuning decides that.
- Scoring the quiz: the evaluation phase decides that. Here the quiz pairs are only written.
- Pairs from the general English corpus, and paraphrasing or augmenting pairs.

## Decisions

### D1. One package, two commands

`dndllm/qa/` has these modules:

- `config`: the settings;
- `templates`: the field renderers and wordings;
- `client`: a `QAClient` protocol, plus `OllamaClient`;
- `check`: the quote-backed check;
- `cache`: stored model replies;
- `build`: sources, templates, model, check, pairs and files;
- `report`.

The CLI gets `dndllm qa build` and `dndllm qa pilot [--sample 50]`, both taking
`--config configs/qa.yaml`. They follow the existing pattern: config errors are one line, a
`BuildError` gives one `FAIL` line, and the exit code is 1.

Alternative: one `generate` command with flags. Rejected: the pilot has its own output and its own
document choice, so two commands read more plainly.

### D2. The D&D link goes through the D&D config

`configs/qa.yaml` names `dnd_config: configs/dnd.yaml` and `cosmere_config: configs/cosmere.yaml`.
The build loads them with their own loaders, so it shares their book lists, `source_dir` and
`out_dir`. It reads the documents from each `out_dir` and builds an id → `fields` map from the
canonical files (read-only). A D&D document with no matching entity is counted, not an error.

Alternative: copy the paths into `qa.yaml`. Rejected: two places to keep in step.

### D3. Templates: one renderer per field

Each supported `(type, field)` has a renderer that returns one of two things:

- the display value and the evidence strings that must appear in the text, for example AC `19` →
  display `19`, evidence `["19"]`; size `L` → `Large`; casting time `[{1, action}]` → `1 action`,
  evidence `["1 action"]`, or `["action"]` for 2024 wording;
- `None` when the shape is unknown, which is counted as `unparsed field`.

Wordings are lists of question forms and answer sentence forms per field, with the entity name
filled in. Some examples:

- "What is the armor class of {name}?" / "{Name} has an Armor Class of {value}."
- "How hard is {name} to hit?" / "{Name}'s Armor Class is {value}."

The form is picked by `seed:pair-id`. The evidence check is case-insensitive at word boundaries
against the document text. Every evidence string must match, or the pair is dropped as
`value not in text`.

Fields that hold lists or objects (speed by type, spell classes, god domains, weapon properties)
give one pair that lists all values; every value is evidence. Ability scores give one pair per
score.

Alternative: one generic "field = value" sentence. Rejected: robotic, and the renderers are needed
anyway to turn codes like `L` and `LG` into words.

### D4. The model call: Ollama chat with a JSON schema

`OllamaClient` POSTs to `{url}/api/chat` with the standard library (`urllib.request`), using:

- `stream: false`;
- `format`: a JSON schema `{"pairs": [{"question", "answer", "quote"}]}`;
- `options`: `temperature 0.2`, `num_ctx 8192`, and `seed` from the config;
- `keep_alive`: from the config.

The system prompt asks for:

- N pairs about different facts;
- self-contained questions that name their subject;
- answers of one to three sentences that use only the text;
- `quote` set to one sentence copied word for word from the text.

The user message is the document text, header line included, so the model sees the system,
edition and book. The reply's `eval_count` and `eval_duration` give tokens per second.
`PROMPT_VERSION` is a constant; changing the prompt means raising it.

`num_ctx 8192` holds the longest document (about 4.3k tokens) plus the prompt and up to six pairs.

A server error (5xx) or a timeout is retried twice, after 5 and 30 seconds, so a 24-hour run does
not end on one bad request; a 4xx (for example an unknown model) fails at once. A reply the model
stopped at the length limit (`done_reason: length`) is marked incomplete.

Alternatives:
- Free-text replies parsed with a regex. Rejected: brittle.
- An OpenAI-compatible library. Rejected: a new dependency for one POST.

### D5. The quote-backed check is on normalised text

Both the text and the pair are normalised:

- NFKC;
- curly quotes and apostrophes become straight;
- dashes are unified;
- whitespace is collapsed.

The quote must appear in the text, compared case-insensitively. The facts in the answer must
appear in the text:

- **Numbers:** `\d+(?:[.,]\d+)*`.
- **Dice:** `\d*d\d+(?:\s*[+-]\s*\d+)?`, compared without spaces.
- **Capitalised names:** words that start with a capital and are not the first word of a sentence,
  and are not in a small list of common words (I, A, The, …). These are compared case-sensitively.

The quote may also be shortened with "...": it counts when every piece has at least four words
and appears in the text. Markup asterisks are removed during normalisation. Numbers and dice in the
question must appear in the text too (names may not: a player may name their own character), so a
question cannot set up a scenario whose answer needs arithmetic we never check.

Drop reasons: `bad reply`, `empty`, `missing quote`, `invented number in question`,
`unsupported fact`, `duplicate question`.

Alternative: fuzzy quote matching. Rejected for now: exact matching is the point of decision A.
The pilot shows how strict it is in practice.

### D6. The cache stores raw replies, append-only

The cache is `data/qa/cache/replies.jsonl`. Each line holds:

- `key`: sha256 of prompt version, model, the request options (temperature, context size, seed,
  schema), the number of pairs asked for, and the document text;
- the document id, the model and the prompt version;
- the raw reply;
- the seconds taken and the eval counts.

Each line is appended and flushed as soon as its reply arrives. A rerun loads the file into a
dict, and a line damaged by a crash is skipped. The check runs on the stored reply every build,
so the check can be tuned without asking the model again. A reply that is incomplete or not the
expected JSON is counted as a bad reply but not stored, so the next run asks for it again.

Alternative: one file per document. Rejected: about 19k small files, and slower to load.

### D7. Pair ids, files and order

- **Pair ids:**
  - Template pairs: `{doc_id}.t.{field}`, or `{doc_id}.t.{field}.{n}` for list fields.
  - Model pairs: `{doc_id}.q.{sha1(question)[:8]}`.
- **Files** in `data/qa/`:
  - `pairs.parquet`: training pairs, from documents in the training set;
  - `quiz.parquet`: test-only pairs, from quiz documents.
  
  Both files share one schema and are written atomically at the end.
- **Pilot output:** `pilot.txt`, which shows each document followed by its kept and dropped pairs.
- **Order:** documents go to the model in config book order, then document order. The pilot
  sample is seeded and stratified by system and type (D&D) or chapter (Cosmere).

### D8. Pairs per document

`n = clamp(round(est_tokens / tokens_per_pair), min_pairs, max_pairs)`. The defaults are 150, 1
and 6.

### D9. Question shapes per pair (added after the pilot)

The questions should sound like a player at the table, as in the assistant's evaluation cases in
the sibling repo (used for style only; none are copied, so they stay a clean test set). Asking the
8B model for "a mix" did not work (pilot v3: 53% "My character", 23% game-master questions). So
the prompt names one shape per pair, drawn from `sha256(index:text)` by fixed shares: plain
What/How/Which/Who/Where 50%, "My character / I" 25%, "What happens when / If" 15%, "Can I / Can a"
10%; no game-master shape. The draw uses only the text, so a stored reply (keyed by prompt version,
model, count and text) always matches its prompt. The model followed its slot in 112 of 114 pairs
(pilot v4). See `notes.md`.

## Risks / Trade-offs

- [Slower than the 18–24 h estimate] → The pilot measures tokens per second and prints the
  estimated full-run time before any long run. The cache means a run can be split over nights.
- [The quote check drops too much, for example quotes that span two sentences or contain `[icon]`
  tokens] → The pilot shows drops by reason. The normalisation rules and the name stop-list are
  small and tunable, and tuning needs no new generation (D6).
- [The capitalised-name rule drops good answers that open with a capitalised common word] → Only
  sentence-initial words are exempt. The stop-list grows from what the pilot shows.
- [5etools field shapes we haven't seen] → A renderer returns `None` and the field is counted as
  `unparsed field`; the report lists the counts per field.
- [The shared GPU and Ollama: other projects' requests queue behind ours, with one parallel slot]
  → The user starts the run at a quiet time. `keep_alive` is a config value, so the model can be
  unloaded afterwards.
- [Ollama not reachable from here (Traefik Bad Gateway, sandbox)] → The address is config. The
  user fixes the route or passes another address. The build stops with one line naming the
  address, and stored replies are kept.

## Migration Plan

None: new output only. To undo, delete `data/qa/` and the new code.

## Open Questions

- The Ollama address that works from WSL once the Traefik route is fixed. This only changes a
  config value.

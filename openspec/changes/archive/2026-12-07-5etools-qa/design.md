# Design

## Context

- **Q&A today** (`dndllm/qa/`, spec `qa-pairs`, archived change `2026-12-06-qa-generation`):
  - `load_sources` reads the training and quiz documents of the D&D and Cosmere builds through
    their configs, plus the D&D entity fields that the template pairs use.
  - Every document gets model-written pairs from `ministral-3-text:8b` in the PCC Ollama, using
    one prompt (`PROMPT_VERSION = 4`) with four player question shapes (50/25/15/10).
  - Pairs pass the quote-backed check (`check_reply`). Replies are cached per document, keyed by
    `[prompt_version, model, options, count, text]`.
  - Only the 50-document pilot has run. The cache holds its replies, and the full run (about
    24 h of GPU for D&D and Cosmere) has not happened.
- **5etools documents** (`data/dnd_5etools/`, spec `dnd-5etools-documents`):
  - 19,466 training and quiz documents: 16,136 adventure (37,545 pairs at 150/1/6) and 3,330
    books (8,390 pairs).
  - `source` is `dnd_5etools`, `system` is "D&D 5e" (the same as the canonical D&D documents),
    `type` is always "Section", and `book_title` is the configured title or the 5etools name.
- **Cosmere** also has `book_kind` adventure: 6 books, about 1,075 documents.
- **The current prompt** says "Do not ask about … the book", which is the opposite of what
  adventure questions need.

## Goals / Non-Goals

**Goals:**
- The cached D&D and Cosmere replies stay valid. Only adventure documents are asked again.
- One run and one output for all three inputs, resumable as now.

**Non-Goals:**
- Tuning the player prompt.
- Changing the check rules for non-adventure documents.
- Generalising the inputs into a list (the shared-code cleanup).
- Any judge pass.

## Decisions

### D1. A third input, wired like the other two

- **Config:** `configs/qa.yaml` gets `fivetools_config: configs/5etools.yaml`, a required key like
  `dnd_config` and `cosmere_config`.
- **Loading:** `load_sources` reads `<5etools out_dir>/documents.parquet` with the same
  `_documents` helper ("run `dndllm 5etools build` first" when empty). It appends those documents
  after D&D and Cosmere. 5etools contributes no entity fields.
- **Why:** this matches the existing wiring; the user picked approach A. A general list of inputs
  waits for the cleanup change, because the D&D entity link would stay a special case anyway.

### D2. Prompt chosen by `book_kind`, with a separate version

- **Two prompt sets** in `prompt.py`:
  - `player`: the current one, unchanged, `PROMPT_VERSION = 4`.
  - `adventure`: new, versioned `"adventure-1"`.
- **Selection:** a document with `book_kind == "adventure"` gets the adventure prompt, in any
  system. Everything else, including the 5etools setting books, supplements and extras, gets
  the player prompt.
- **Cache key:** `reply_key` takes the version as `int | str`. The player key is byte-identical to
  today's, so the stored replies still match. An adventure reply can never match a player key.
- **Why per `book_kind` and not per source:** an adventure is GM-facing text whatever the
  system, and Cosmere adventures have the same "who is in this room" content. Cost: the few
  Cosmere adventure documents in the old pilot sample are asked again.
- **Alternative:** adventure prompt for 5etools only. Rejected because it gives the same kind
  of text two different treatments.

### D3. The adventure prompt

- **Input:** the system prompt is built from the shapes, the count and the adventure title
  (`book_title`). The cache key already covers it through the text, whose header line contains the
  title.
- **Shapes and shares** (drawn from the text as today, `shapes_for` generalised over a shape
  table):
  - plain, 40: "Who", "What", "Where", "Which" or "How", naming the adventure;
  - location, 20: what the characters can find or meet at a named place or area of the adventure;
  - situation, 20: "What happens if the characters …" in the adventure;
  - running, 20: how the Dungeon Master runs a scene, creature or event, answered only from the
    text.
- **Rules kept:** answer only from the document, no calculation, quote copied word for word, game
  terms kept.
- **Rules changed:**
  - every question contains the title exactly as given;
  - questions name places, areas and people exactly as the document writes them, and only those
    it names (adventure-2: adventure-1 gave the example "area K20", which the model copied into
    documents without area labels);
  - no calculating, counting or adding up, numbers in digits or in words (adventure-3);
  - questions still never ask about page numbers or the document's heading line itself.
- **Note:** the wording is tuned in the pilot, and each wording change bumps the version
  ("adventure-2", …).

### D4. The title check

- **Where:** `check_reply` gets an optional `title`. When it is set, a question that does not
  contain the normalised title (case ignored, same `normalise` as the quote check) is dropped
  with the new reason `question without the adventure's title`. The reason goes into
  `DROP_REASONS` and the report.
- **Order:** after the empty and duplicate checks, before the quote check. Each pair gets one
  reason.
- **Area labels:** the question check also treats area labels ("K20", "M12a") like numbers: one
  missing from the text drops the pair as an invented number. The answer's name check already
  caught them. Added after the pilot.
- **Number words in answers:** the answer check reads numbers written in words ("eleven",
  "two hundred and fifty") as values. Each must be in the text in words or digits, so
  "twenty-five gold pieces" matches "25 gp" but a counted "eleven" is dropped. A lone "one" is left
  out (mostly a pronoun), and so are ordinals ("fourth"). It applies to every document. Added after
  the pilot, because the adventure-3 prompt alone did not stop the counting.
- **Why exact containment:** the prompt gives the exact title, so a fuzzy match would only
  hide prompt problems that the pilot should show.

### D5. Pair records and report

- **Schema:** `PAIR_SCHEMA` gains `book_kind` after `book_title`, set from the document for
  template and model pairs alike.
- **Report:** `format_build` adds a "by book kind" line.
- **Why:** no full output exists yet, so adding the column breaks nothing.

### D6. Pilot by input

- **Default sample:** split evenly over the inputs (the document `source`: dnd, cosmere,
  dnd_5etools) instead of over the systems. 5etools shares "D&D 5e" with the canonical
  documents, so splitting by system would mix them. The D&D and Cosmere strata stay as today.
- **`dndllm qa pilot --source dnd_5etools`:** samples only that input. The sample is 3/5 adventure
  documents and 2/5 the rest, rounded, and round-robin over books inside each group, so it covers
  many adventures and books. The estimate covers that input's tokens only.
- **`--source`:** choices are the inputs present. An unknown name fails like other CLI argument
  errors.
- **Why:** the user reads the new prompt's pairs on their own before any GPU-hours run.

## Risks / Trade-offs

- **[The model shortens long titles]** ("Dragon Delves: A Copper for a Song" → "A Copper for a
  Song"), so many pairs are dropped. → The pilot counts the title drops. If they are high, add an
  optional short title to the 5etools config (a follow-up, not now).
- **[Compilations]:** in books like Tales from the Yawning Portal, the inner adventure's name is the
  chapter, not the title. Questions then name the book, which is still unambiguous.
- **[Adventure answers drift into advice]** in the running shape. → The quote and fact checks still
  apply. The pilot reading decides whether the shape stays.
- **[26 more GPU hours]** → It is resumable. The full run needs the user's go-ahead.
- **[The default pilot sample changes]** (three inputs instead of two systems). → Earlier
  replies that are still sampled come from the cache. The rest are asked once.

## Migration Plan

Nothing to migrate: `data/qa/` has only the pilot cache. Stored player-prompt replies keep their
keys. Rollback is reverting the change. The cache simply holds some unused adventure replies.

## Open Questions

- The exact adventure prompt wording and whether the 40/20/20/20 shares hold. Both are settled
  by reading the pilot; they change only prompt text and the version, not the specs.

# dndllm

Train our own tabletop-RPG language model **from scratch** on a single
8 GB consumer GPU, and build the tools to watch it learn.

## What the bot is

A chat assistant for tabletop role-playing games, trained on the games'
own books. You can ask it about rules, monsters, spells, items and lore,
and it answers in the voice of the setting. It always knows which game and
edition it's talking about.

Systems it covers:

| System | Status |
|---|---|
| D&D 5e, 2014 rules | first |
| D&D 5e, 2024 rules | first |
| Cosmere | next |
| Other systems | later |

The name is `dndllm` because D&D came first. The pipeline is
system-agnostic: adding a game means adding its books as a new source.

The finished model is importable into [Ollama](https://ollama.com) (Qwen3
architecture, GGUF export), so other apps can use it.

Inspired by [Lyra](https://github.com/luka0x12/Lyra), a 326M-parameter model
pretrained from scratch on one RTX 3060 Ti.

> **Status:** Phase 0 (foundations). See [ROADMAP.md](ROADMAP.md).

## Getting started

Requires [uv](https://docs.astral.sh/uv/) and an NVIDIA GPU with a recent
driver (developed on an RTX 5070 Laptop GPU under WSL2).

```sh
uv sync                      # create .venv with the locked dependencies
uv run dndllm gpu-check      # can this machine train with our stack?
uv run dndllm trial-run          # tiny training run on the GPU, must PASS
uv run dndllm trial-run --device cpu   # same on CPU, a few seconds
```

`gpu-check` tests CUDA, bf16, Flash Attention and `torch.compile` one by one
and gives a hint for anything that fails. `trial-run` trains a tiny throwaway
model on a bundled public-domain text and passes if the loss drops by at least
30%. Add `--json` to `gpu-check`, or `--out runs/trial-run.json` to `trial-run`, for a
machine-readable result.

On WSL2, an AI agent's sandbox can hide the GPU. If `gpu-check` says CUDA is
not available while `nvidia-smi` works, run the command outside the sandbox.

### Build the general corpus

The model learns English from public text before it sees any books. One command downloads,
filters and cleans it into `data/corpus/` (git-ignored), following `configs/corpus.yaml`:

```sh
uv run dndllm corpus build    # FineWeb-Edu + Cosmopedia + Gutenberg fiction, ~70/20/10
uv run dndllm corpus status   # progress per source; never touches the network
```

- The 3B-token stage downloads about 20 GB and takes a few hours. Run it in your own terminal.
- Stop it any time: running the same command again resumes from the last finished shard.
- To grow the corpus later (e.g. to 7B for the full model), raise `target_tokens` in the config
  and run `build` again. It only appends; existing shards and validation slices never change.
- Token counts are estimates (characters ÷ 4) until our tokenizer exists.
- Optional: set `HF_TOKEN` for higher Hugging Face download limits.

### Build the D&D documents

The reviewed D&D entities from the C# project (`../DndMcpAICsharpFun/books/canonical/`,
read-only) become one training document each in `data/dnd/` (committed encrypted), following
`configs/dnd.yaml`:

```sh
uv run dndllm dnd build   # offline, takes seconds; safe to re-run
```

- Every document starts with a header naming its book, and for the core books its edition, for
  example `D&D 5e (2024) · Player's Handbook · Spell: Ice Storm`, so the model keeps 2014 and
  2024 rules apart. Supplements and setting books work with both, so they name no edition
  (`D&D 5e · Xanathar's Guide to Everything · …`). Setting, book kind, type and failed review
  checks are stored as metadata.
- Declined and empty entities are left out; wrapped PDF lines are rejoined, and stat blocks keep
  their layout.
- Classes, subclasses, feats, races, backgrounds, items, weapons and armor end with a `Facts:`
  block written from the entity's structured fields: hit die, saving throws, prerequisites,
  speeds, damage, cost and the like, plus a clean class table. Nothing in it is computed. A book
  table goes into the facts block of the class or subclass it belongs to ("Rogue", "Life Domain
  Spells"). Other book tables, such as "Trinkets", become documents of type `Table`. The report
  counts facts blocks and tables, and names any field it could not turn into text.
- About 2% of entities are held out for validation (`validation.parquet`), and about 5% are
  trained on but never used for Q&A (the quiz set). `holdout.json` records every entity's set,
  and later builds never change it. Delete `data/dnd/` only if you mean to draw new sets.
- A new book file must be added to `configs/dnd.yaml` (mapped or skipped), or the build stops.

### Build the Cosmere documents

The Cosmere RPG PDFs in `Cosmere/` (local, read-only, never committed) become one training
document per titled section in `data/cosmere/` (committed encrypted), following `configs/cosmere.yaml`:

```sh
uv run dndllm cosmere build   # offline; the first run reads every PDF (~8 minutes), later runs
                              # reuse data/cosmere/extract/ and take seconds
```

- Every document starts with a header naming the setting, the book and the section's heading
  path, for example `Cosmere (Stormlight) · Stormlight Handbook · Character Creation › Step 3:
  Attributes`; general material names no setting (`Cosmere · GM Rules Overview · …`).
- Game icons become word tokens where they sit (`[1 action]`, `[reaction]`, `[opportunity]`):
  from the books' accessibility labels, or from the icon's shape, learned from the labelled ones.
  Shapes that match nothing are counted in the report.
- Sections are cut at chapter, section and subsection headings (found by font size), and again at
  minor headings when longer than about 1,500 tokens. Contents, index and credits are skipped;
  running headers, page numbers, watermarks and drop caps are removed.
- The hold-out sets work as for D&D (`validation.parquet`, the quiz set, `holdout.json`).
- A new PDF must be added to `configs/cosmere.yaml` (mapped or skipped), or the build stops.

### Build the D&D documents from 5etools

The 5etools books and adventures in `sources/5etools/` (v2.28.0, committed encrypted; unlock the
checkout first) become one training document per titled section in `data/dnd_5etools/` (committed
encrypted), following `configs/5etools.yaml`:

```sh
uv run dndllm 5etools build                         # offline, a few seconds
uv run dndllm tokens build --source dnd_5etools     # its token files, with the current tokenizer
```

- This adds the 98 adventures and the books the canonical entities do not cover. The 18 books
  `dndllm dnd build` already reads, the adventures printed inside them, the DM screens and the
  Rick and Morty book are skipped. Every 5etools source must be listed in the config (mapped or
  skipped), or the build stops.
- 5etools markup becomes plain text (`{@creature goblin|MM|goblins}` → `goblins`). Lists and
  tables become text lines, and embedded stat blocks become `Stat block: <name>`. Unknown markup
  is kept as text and counted in the report.
- Headers name the setting unless it is the Multiverse, for example `D&D 5e (Ravenloft) · Curse
  of Strahd · Chapter 3: The Village of Barovia › Areas of the Village`.
- Every document is tagged edition `both`; `source_edition` is 2024 for material published from
  the 2024 Player's Handbook (2024-09-17) onward, 2014 before.
- The hold-out sets work as for D&D and Cosmere.

### Build the question-and-answer pairs

Pairs for instruction tuning come from the D&D, Cosmere and 5etools documents (run all three
document builds first), following `configs/qa.yaml`. They are written to `data/qa/` (committed encrypted). Book text goes only to the local
Ollama and MLflow named in the config, never to a cloud API.

```sh
uv run dndllm qa pilot    # ~50 documents: read data/qa/pilot.txt, see the speed and the estimate
uv run dndllm qa pilot --source dnd_5etools   # the same, for one input only (dnd, cosmere, dnd_5etools)
uv run dndllm qa build    # every document; resumable, so stop it any time and run it again
uv run dndllm qa partial  # the training pairs available now, without the model (seconds, CPU)
```

- **Template pairs** state D&D stat facts (AC, CR, spell level, range, rarity, …) as full
  sentences. A pair is kept only if its value appears in the document text (`style: stat`).
- **Model pairs** come from the local model, about one per 150 document tokens (1 to 6). Each
  answer comes with the sentence it was taken from. A pair is kept only if that sentence is in the
  document, and every number, dice expression and name in the answer is too (`style: explain`).
- **Adventure documents** (book kind `adventure`, in any system) get their own prompt: questions a
  Dungeon Master would ask (plain, a location, a situation, running it), each naming the adventure.
  A question without the adventure's title is dropped. Other documents get the player prompt.
  Every pair records its document's book kind.
- Validation documents get no pairs. Quiz documents get pairs in `quiz.parquet`, which is a test
  set only and is never trained on. Training pairs are in `pairs.parquet`.
- Every model reply is stored in `data/qa/cache/replies.jsonl` as soon as it arrives. A rerun only
  asks for documents without a reply, and a new prompt version, model or model setting asks again.
  A broken or cut-off reply is not stored, so the next run asks for it again. Server errors and
  timeouts are retried twice before the build stops.
- Each document the model is asked about makes one MLflow trace in the config's experiment (the
  request, the reply, tokens, kept and dropped pairs). Stored replies make none. Remove
  `mlflow_tracking_uri` and `mlflow_experiment_id` from the config to turn tracing off.
- Generation needs the GPU (about two days for everything), so don't run it while training. Commands
  that reach Ollama must run outside the agent sandbox.
- **Partial pairs** (`qa partial`) are for training before the full build has run. They hold every
  training document's template pairs plus the model pairs of documents whose reply is already
  stored, in `data/qa/pairs-partial.parquet` only. The model is never asked and nothing is stored or
  traced; `pairs.parquet` and `quiz.parquet` are not touched. Quiz documents give no training
  pairs; their template pairs go to `data/qa/quiz-partial.parquet`, for `dndllm quiz` only. On
  2026-12-14 this gave 58,274 training pairs (58,261 template pairs, all D&D, and 13 model pairs)
  and 5,822 quiz pairs (5,647 with expected facts).
- Every template pair carries its **expected facts** (`expected`): the facts its answer states that
  its question does not, as groups of alternatives. The quiz passes a model's answer when it states
  every one. Short codes from stat blocks ("LE", "V, S") are left out: with spaces dropped, the
  matcher would find them inside any word. Still loose: a wider wrong value that contains the
  right one passes ("neutral" in "neutral evil"). Most
  stored pilot replies were made with an older prompt or for documents whose text has changed since,
  so they no longer count; Cosmere has no partial pairs.

Quality gates (run before calling a change done):

```sh
uv run ruff check   # lint
uv run pytest       # CPU tests; GPU tests run only when a GPU is visible
```

### Check the model against Ollama

`dndllm/model/` holds our own Qwen3-layout model; `configs/model/small.yaml` is the proving-run
size (124.3M parameters, 2,048 tokens of context). This proves that Ollama runs an exported model
exactly as our code does:

```sh
uv run dndllm model ollama-check --url http://<Ollama address>:11434   # about 30 seconds
```

- It trains a tiny model on public-domain text, imports it as `dndllm-test`, compares replies and
  token ids for six prompts, and deletes it again. It refuses to run if that name is taken.
- Run it again after changing the model, the export or the tokenizer, or after an Ollama upgrade.
- The PCC Ollama has no host port; its container address changes when it is recreated:
  `docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}'
  personalcommandcenter-ollama-1`.

### Train the tokenizer and build the token files

Our own byte-level BPE tokenizer (32,768 tokens) learns from about 1 GB of text: the general
corpus at 70/20/10 plus D&D and Cosmere text boosted to 10%, so names like "Roshar" and
"Tiamat" get whole tokens. It splits text like Qwen2 (every digit its own token, so "1d8" stays
clean) and reserves `<|endoftext|>`, `<|im_start|>` and `<|im_end|>`. Settings live in
`configs/tokenizer.yaml`; the tokenizer is committed encrypted in `data/tokenizer/`, and the token files stay
local in git-ignored `data/tokens/`.

```sh
uv run dndllm tokenizer report   # compare domain weights 0 / 0.10 / 0.25 (one training each)
uv run dndllm tokenizer train    # train and save to data/tokenizer/ (minutes)
uv run dndllm tokens build       # every document → uint16 token files in data/tokens/
uv run dndllm tokens status      # exact documents and tokens per source and split
```

- Order: build the corpus, D&D and Cosmere documents first; then report, train, build tokens.
- The report trains one full-size tokenizer per weight; for a quick look use
  `--sample-chars 100000000` (a tenth of the sample).
- Token files are one set per source (FineWeb-Edu, Cosmopedia, Gutenberg, D&D, Cosmere), so the
  training mix is chosen at training time. About 2 bytes per token: ~6 GB for the 3B stage.
- `tokens build` takes roughly 30–60 minutes on 12 threads, CPU only. Stop it any time; running
  it again resumes from the last finished file, and a grown corpus only adds its new shards.
- Token files remember the tokenizer that made them. After retraining the tokenizer
  (`tokenizer train --force`), rebuild them with `tokens build --retokenize`.

### Train the model

```sh
uv run dndllm train --config configs/train/pretrain.yaml   # start, or continue a stopped run
```

Run it inside tmux so it survives closing the terminal:

```sh
tmux new -s train
cd ~/projects/dndllm
source .venv/bin/activate
dndllm train --config configs/train/pretrain.yaml
```

tmux keys: press Ctrl-b, let go, then the key.

| Keys | What it does |
| --- | --- |
| Ctrl-b d | detach: leave tmux, training keeps going |
| Ctrl-b [ | scroll mode: arrows / PgUp / PgDn to scroll the output, q to leave |
| Ctrl-b c | new window in the same session (e.g. for `nvidia-smi`) |
| Ctrl-b n / Ctrl-b p | next / previous window |
| Ctrl-b w | pick a window from a list |
| Ctrl-b % / Ctrl-b " | split the window side by side / top and bottom |
| Ctrl-b o | jump to the other split |
| Ctrl-b x | close the current split or window (asks first) |
| Ctrl-b ? | list every key |

| Command (outside tmux) | What it does |
| --- | --- |
| `tmux ls` | list sessions |
| `tmux attach -t train` | go back into the training session |
| `tmux kill-session -t train` | end the session (stop training with Ctrl-C first) |

- tmux does not survive a laptop restart or WSL shutting down. Afterwards start a new session and
  run the same command: it continues from the newest complete checkpoint, deletes a checkpoint
  that was half-written when the machine went down, and the old `runs/pretrain/lock` does not
  block it.
- Ctrl-C saves and stops; the same command continues exactly where it stopped. It also saves every
  15 minutes, keeping the newest two checkpoints plus the milestones (1.5 GB each).
- It refuses to continue if the config, model, tokenizer or token files changed.
- `runs/pretrain/metrics.jsonl` holds every step's numbers and the held-out scores: general
  English, D&D, 5etools and Cosmere separately, plus what the model writes when it continues the
  config's prompts.
- The same numbers and text show up in MLflow within seconds: open <http://mlflow.pcc.localhost>,
  switch to **Model training** at the top left, then open the `dndllm` experiment. The text
  is under a run's **Artifacts**. Training goes on when MLflow is down, and sends the rest later;
  if the run ended meanwhile, run the same command again.
- The whole run takes about 27 hours on the RTX 5070 Laptop. If the GPU runs out of memory, close
  other GPU programs (Ollama keeps its model loaded).
- Besides the raw numbers, MLflow shows a `readable/` group: the training loss averaged over the
  last 100 steps, and copies of the loss and held-out curves from step 500 on, so the steep first
  steps do not flatten the charts.

### Train on the game text (stage 2)

Stage 2 starts from the finished stage 1 model and reads mostly game text (60%; each game text
about 4 times), at a third of stage 1's learning rate. A first try that read the game text 15
times began memorizing it after about 3 reads: its held-out game scores rose again while its
training loss kept falling. In tmux, as above:

```sh
uv run dndllm train --config configs/train/domain.yaml
```

- It takes about 1 hour and writes to `runs/domain-short/`. Ctrl-C, continuing and MLflow work as in
  stage 1.
- `init_from` in the config names the stage 1 checkpoint. Only its weights are used; the learning
  rate starts a new warmup. Continuing is refused if that checkpoint file was replaced (moving it
  is fine; a backup is in `~/projects/dndllm-weights/pretrain/`).
- The first held-out scores (step 0) are the stage 1 model on today's held-out text: the baseline.
  Stage 2 has worked when the D&D, 5etools and Cosmere scores end clearly below their step-0
  values, English ends less than 0.1 above its step-0 value, and the samples use the games' words.
  If a game score starts rising while its training loss keeps falling, the model is memorizing.
- Result (2026-12-13): this run also had its best game scores at step 1,000 (about 3 reads):
  D&D 1.954, 5etools 2.316, Cosmere 2.415, English 3.168 (step 0: 2.241, 2.545, 2.848, 3.092).
  `runs/domain-short/checkpoints/step-000001000.pt` is the stage 2 model.

### Train on the Q&A pairs (stage 3)

Stage 3 starts from the stage 2 model and teaches it to answer questions. Each Q&A pair becomes a
chat conversation: a system line naming the game and edition (for example `D&D 5e 2024`), the
question, the answer. Only the answer counts in the loss. 80% of every step is conversations, 20%
ordinary English and game text, so the model does not forget them. Until the full Q&A build has
run, it trains on the partial pairs (almost all D&D stat facts; no Cosmere). In tmux, as above:

```sh
uv run dndllm qa partial                                 # the pairs file (seconds, no model)
uv run dndllm train --config configs/train/instruct.yaml
```

- It takes about 10 minutes (180 steps, each pair read about 3 times) and writes to
  `runs/instruct/`. Ctrl-C, continuing and MLflow work as in stage 1.
- At the start it reports how many pairs it trains on, how many are held out (2% of the
  documents, never trained on) and how many passes over the pairs it makes. A pair of another
  document with the same question and answer as a held-out pair (the same creature in another
  book) is not trained on either: 128 pairs on the partial pairs. `runs/instruct/` (2026-12-14)
  was trained before that rule, on those 128 pairs too. Continuing is
  refused if the pairs file was rewritten with other pairs.
- At every validation (every 20 steps) it scores the held-out pairs, as `held-out pairs` in the
  console and `held_out/pairs` in MLflow, counting the answers only. The held-out text scores
  stay on the board: English and the game texts should not climb much.
- It also answers the config's sample questions and four held-out pairs, printed with the expected
  answer and saved under `samples/` in MLflow. A good answer has the right number, in the pair's
  wording, and then stops.
- Pick the checkpoint with the lowest held-out pairs score; milestones are kept every 60 steps
  (one pass over the pairs). If the score turns up while the training loss keeps falling, the
  model is memorizing the pairs.

### Long context (8,192 tokens)

The app this model is meant for (DndMcpAICsharpFun, instead of Ministral) gives its chat model
8,192 tokens: persona, tools, history, search results and the answer. The model was trained on
2,048. This run continues the stage 2 model at 8,192 tokens with a larger rotary base (10,000 →
500,000, `configs/model/small-8k.yaml`), mostly on whole books (the only long text) and a little
game text. In tmux, as above:

```sh
uv run dndllm train --config configs/train/long.yaml
```

- About 2.3 hours (1,526 steps; about 12,000 tokens/s, 6.25 GB of GPU memory), into `runs/long/`.
  The start report says `context 2,048 → 8,192, rotary base 10,000 → 500,000`.
- At every validation (every 200 steps) it also prints, and sends to MLflow under `long/`:
  - **English by quarter** of the 8,192-token window: the later quarters should be as low as the
    first, or lower (the model uses the text further back).
  - **At 2,048 tokens:** every source scored in windows of the old length, comparable source by
    source with stage 2 at step 1,000 (fineweb_edu 3.19, cosmopedia 2.39, gutenberg 4.58, dnd
    1.95, 5etools 2.32, cosmere 2.42): they should stay close. The English line is not comparable:
    this run weighs the sources differently (half gutenberg, whose score is highest). The long game
    scores come from few windows (cosmere 3, dnd 9, 5etools 19); the line says so.
  - **Find the number:** a five-digit number hidden at 10%, 50% or 90% of a 2,000-, 4,000- or
    8,000-token passage of a book, asked for at its end. Step 0 is the baseline (the base model
    may not follow the pattern at all); at the end, 8,000 tokens should do about as well as 2,000.
- A run of 2,048 tokens or less prints and logs exactly what it did before.

### Tool conversations (learn from Ministral in the app)

To replace Ministral in DndMcpAICsharpFun, the model must choose the app's search tools and answer
from what they return. It learns that from recorded conversations: the app answers our own
questions with Ministral as always, while a small relay between the app and Ollama writes down
what Ministral saw and said. The app's code and its 124 eval questions are never touched or read.

**1. Write the questions** (seconds; 22 batches of 50):

```sh
uv run dndllm toolchat questions      # → data/toolchat/questions/, settings in configs/toolchat/questions.yaml
```

They ask for facts of our template pairs in several wordings, only from books the app holds; 5%
are about made-up names. 10% come from the documents stage 3 holds out and are only for scoring.

Batches 11 to 14 (`configs/toolchat/extra.yaml`) are for the app's other tools: 60 rules questions
(`data/toolchat/rules.yaml`, our own, every fact checked against the rule text), 50 about crafting
(worked out from the published rules), 30 lists, and 60 more made-up names. Rules, crafting and
list questions count only when Ministral used the right tool. 10% of each kind are held out.

Batches 15 to 22 (`configs/toolchat/choice.yaml`) are for choosing the tool and admitting what was
not found: 150 more rules questions (`rules-2.yaml`), 150 made-up names put together from parts,
and 50 pairs of look-alikes that need different tools (`look-alikes.yaml`: "How does grappling
work?" and the feat Grappler; what an item costs in a shop and to craft). 20% are held out, pairs
and topics as a whole. A new set goes at the end of `extra` in `questions.yaml`: batches that were
recorded must not change.

**2. Record** (8 to 10 minutes of GPU per batch). In one tmux window the relay, with Ollama's
current address (`docker inspect personalcommandcenter-ollama-1 | grep IPAddress`):

```sh
uv run dndllm toolchat relay --to http://172.18.0.12:11434
```

In another, point the app at the relay and ask the questions:

```sh
cd ../DndMcpAICsharpFun
docker compose -f docker-compose.yml -f ../dndllm/configs/toolchat/app-override.yml up -d app
cd ../dndllm
scripts/toolchat-record.sh 1          # one batch; without the 1, every batch left
```

Ctrl-C stops it; the same command goes on with the first batch that has no report. It refuses to
start without the relay, or when the app does not use it. **When done, put the app back** (without
the relay it has no chat and no search), then stop the relay:

```sh
cd ../DndMcpAICsharpFun && docker compose -f docker-compose.yml up -d app
```

**3. Build the conversations** (seconds):

```sh
uv run dndllm toolchat build          # → data/toolchat/conversations.parquet
```

Only questions Ministral answered correctly from the tools' results are kept. Two sorts of those
are not trained on either: muddled answers (they fail our stricter score, below) and
conversations begun with a tool that does not fit the question. The report counts them, says how
many passed per kind of question, and how long they are: go on after batch 1 only when at least
80% fit 8,192 tokens.

**4. Train and check:**

```sh
uv run dndllm train --config configs/train/tool-choice.yaml
uv run dndllm toolchat check runs/tool-choice/checkpoints/step-<n>.pt --config configs/train/tool-choice.yaml
```

Set `total_tokens` first, so that the start report says about 3 passes over the tool
conversations. `toolchat_repeat` names kinds of questions that a pass reads more than once. (The
first run, without batches 15 to 22, was `configs/train/toolchat.yaml`.) Each validation asks 12
held-out conversations, every kind in turn (1 to 3 minutes), the check asks all of them. The
scores, also in MLflow under `toolchat/`:

- **tool call:** the model's first turn is a tool call that parses;
- **right tool:** it names a tool that fits the kind of question (`same_tool`: the very one
  Ministral called first);
- **answer:** given the recorded tool results, its answer states every expected fact, and the first
  number (or school, size, rarity, …) it states is the right one; for a made-up name, its first two
  sentences say it was not found. `app_rule` is the app's kinder rule alone: the fact is anywhere.

The check also shows right tool and answer for each kind of question: most questions need
`search_entities`, so only those lines say whether the model really chooses.

Everything in `data/toolchat/` holds book text and is committed only encrypted.

### Score a checkpoint (the quiz)

`dndllm quiz` asks a checkpoint questions it never trained on and gives a scorecard, to choose
between checkpoints and runs. It answers with our own code (no Ollama, no export), greedily, so the
same checkpoint always gets the same score. It needs the training config of the checkpoint's run.
On the GPU, in tmux (about 10 minutes for the whole quiz):

```sh
uv run dndllm qa partial      # once: the quiz pairs (data/qa/quiz-partial.parquet)
uv run dndllm quiz runs/instruct/checkpoints/step-000000180.pt --config configs/train/instruct.yaml
uv run dndllm quiz <checkpoint> --config <its config> --limit 300   # a quick sample
```

- **Quiz pairs:** the template pairs of the quiz documents (2% of documents, never trained on):
  stat questions such as "What is the Armor Class of X?". Passed when the answer states the
  expected facts. Scored overall, per game and edition, and per question type.
- **DndMcpAICsharpFun questions:** that project's chat-eval questions (`reference` 71,
  `crosscheck` 53), read in place from `../DndMcpAICsharpFun/Tools/ModelEval/cases/`, passed by
  the same rule as its `FactMatcher` (ported in `dndllm/quiz/match.py`). Its chat (Ministral with
  retrieval) aims for 90%. Never tune on `crosscheck`: it is for scores only. Their edition is
  "2014"/"2024" in the question, else the evidence books (`books_2024` in `configs/quiz.yaml`).
- **Spot-checks:** questions about things that do not exist (`spot_checks` in the config), shown
  next to the `not-found` cases for you to read: a good answer says it does not exist.
- The report, every question with its expected facts, answer and result, is
  `runs/<run>/quiz/<checkpoint>.json` (`-sample-N` for a sample). MLflow gets one run per checkpoint
  in the experiment `dndllm-quiz`, so checkpoints compare side by side; compare only runs with the
  same `sha256/*` params (the same questions).
- Quiz pairs use 40 answer tokens, the DndMcpAICsharpFun questions 160 (`configs/quiz.yaml`).

### Chat with the model (Ollama)

`dndllm model ollama-load` exports a checkpoint (`runs/<run>/export/<checkpoint>.gguf`) and loads it
into Ollama with the chat format it was trained on, its end markers as stop words, greedy answers
and a default system line. Then chat with Ollama's own chat, or any Ollama UI on the PCC:

```sh
uv run dndllm model ollama-load runs/instruct/checkpoints/step-000000180.pt \
  --config configs/train/instruct.yaml --url http://<Ollama address>:11434   # --replace to update
docker exec -it <ollama container> ollama run dndllm
>>> /set system D&D 5e 2014        # the edition (default D&D 5e 2024; Cosmere: /set system Cosmere)
>>> What is the Armor Class of an owlbear?
```

- The model was trained on one question at a time, so long multi-turn chats drift.
- Ollama keeps a copy of the weights; remove it with `ollama rm dndllm`. Commands that reach
  Ollama must run outside the agent sandbox.

## The idea

A model starts out knowing nothing, not even English. A few game books
(~4M tokens for 19 D&D books) are far too little to learn language from;
the model would just memorize them. So training happens in three stages:

1. **Pretrain** on general English text (billions of tokens) so it learns
   language.
2. **Domain training** on the game books (D&D, Cosmere, …), mixed with some
   general text, so it learns each system's content and voice.
3. **Instruction tuning** on question-and-answer pairs tagged with their
   system and edition, so it answers like an assistant and never mixes
   rules between games.

We prove the pipeline on a small model (~125M parameters) before the full
Lyra-size run (~350M).

## Observation

Part of the project is being able to see what's happening:

- live training charts (MLflow);
- per-run metric logs;
- sample generations at each checkpoint;
- separate scores on general text and on each game system;
- a rules quiz per system;
- side-by-side run comparison.

## Hardware

- NVIDIA RTX 5070 Laptop GPU (8 GB VRAM)
- 64 GB RAM
- WSL2 (Linux)

## Data and copyright

The D&D and Cosmere material comes from commercial sourcebooks and is used for
personal training only. It is **never committed or published readable**:

- **Encrypted in the repo** (git-crypt, see `.gitattributes`): the 5etools source
  JSON in `sources/5etools/` and the built documents and tokenizer in `data/dnd/`,
  `data/dnd_5etools/`, `data/cosmere/`, `data/qa/` and `data/tokenizer/`. Without the key they are binary
  blobs. After cloning, unlock them with `git-crypt unlock <key file>`.
- **Local only, git-ignored**: the book PDFs, the general corpus (`data/corpus/`,
  downloadable again), token files (`data/tokens/`, rebuilt in minutes), the
  Cosmere extraction cache, runs, checkpoints and model weights. Weights are
  backed up outside the repo and never pushed anywhere.

## How we work

- Changes are planned and tracked with [OpenSpec](https://github.com/Fission-AI/OpenSpec)
  in `openspec/`: propose, apply, archive.
- Python is managed with [uv](https://docs.astral.sh/uv/).
- Agent workflow and conventions: [CLAUDE.md](CLAUDE.md).

## License

Code is released under the [Apache License 2.0](LICENSE); see also
[NOTICE](NOTICE). This license does not cover any D&D source material or
anything trained or derived from it.

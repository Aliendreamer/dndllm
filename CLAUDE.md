# dndllm

Train our own tabletop-RPG language model from scratch on one 8 GB GPU (RTX 5070 Laptop, WSL2),
Lyra-style, plus our own tools to observe training. Systems: D&D 5e 2014 + 2024 first, Cosmere next,
others later — the pipeline is system-agnostic and every document/Q&A pair is tagged with its system
and edition. The model uses the Qwen3 layout so it can be imported into Ollama. See `ROADMAP.md`
for the goal and phases; stack decisions and their reasons are in the Serena memory
`decisions/tech-stack`.

- Work is planned and tracked with **OpenSpec** (`openspec/`): propose a change, apply it, archive it.
- D&D source data lives read-only in `../DndMcpAICsharpFun/books/` — never modify it.
- The books are copyrighted. Source data (`sources/`) and the built documents and tokenizer
  (`data/dnd`, `data/dnd_5etools`, `data/cosmere`, `data/qa`, `data/tokenizer`) are committed
  **only encrypted** with git-crypt (`.gitattributes`; unlock with `git-crypt unlock <key>`). Never add a data path without
  a git-crypt rule. The corpus, token files, extraction caches, runs, checkpoints and model weights
  stay local and git-ignored; weights are backed up off the repo, never pushed anywhere.

<!-- setup-flow:start -->
## MANDATORY workflow

**For ANY feature, change, or bugfix you MUST follow the `developer-flow` skill.** Invoke it at the
start of implementation work; do not skip or reorder its steps: brainstorm → plan/proposal →
implement (TDD) → simplify → code review → run the repo's quality gates → report → user approval and
manual verification before archive/commit. If a change adds or modifies a web endpoint, create or
update its `.http` file as part of the same change.

**Prefer semantic code tools for code search and edits** — e.g. Serena MCP or your editor's LSP
(`find_symbol`, `replace_symbol_body`, `find_referencing_symbols`) — over raw text/grep where a
semantic tool applies.

**After finishing a task, optimize skills when there's concrete feedback for it.** If the session
surfaced specific learnings about how a skill performed — an activation gap, a regression, missing or
misleading guidance, or a confirmed improvement — refine that skill (use a skill-optimizing skill if
one is available) before moving on. Only when the feedback is specific; skip it otherwise.
<!-- setup-flow:end -->

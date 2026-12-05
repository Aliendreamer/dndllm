# Project scope — what the bot is

- A chat assistant for **tabletop RPGs**, trained from scratch on the games' own books: answers rules/monsters/spells/items/lore questions in the setting's voice, always aware of which system and edition.
- Systems: **D&D 5e 2014 + 2024** (first), **Cosmere** (next), **other systems later**. Repo name stays `dndllm` (D&D came first). User: "this does not change a bit for us".
- Design consequences (already in ROADMAP/README):
  - **System-agnostic data pipeline**: reads "a book from system X", not hard-wired to `DndMcpAICsharpFun` formats.
  - **Tag every document and Q&A pair with system + edition** (e.g. `D&D 2014`, `D&D 2024`, `Cosmere`) so rules never mix. This also answers the earlier "2014 vs 2024" question: keep both, tagged.
  - **Tokenizer trained on all systems' text from day one** (D&D + Cosmere) — adding vocab later means retraining the tokenizer and re-tokenizing all data.
- The system is named **"Cosmere"** (not "Cosmere RPG" / "CosmereRpg") — use that name in tags, docs and code. Source = its rulebooks/game books (not the novels), in `Cosmere/` at the repo root (git-ignored, 156 files, 1.9 GB: rulebooks, adventures, plus maps/tokens/art/handouts/zips). Not yet extracted.
- D&D books are in `D&D/` at the repo root (git-ignored, 405 files, 1.2 GB). Extracted D&D text also exists in `../DndMcpAICsharpFun/books/` (conversion-cache + canonical).
- Open decision: start D&D-only vs extract Cosmere first (see conversation 2026-12-05).
- Copyright: Cosmere books are copyrighted too — same local-only rule as D&D.

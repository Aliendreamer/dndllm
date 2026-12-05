# Working style: decisions one by one, explicit go

- The user decides things **one decision at a time**. Present one decision (options + recommendation), then stop and wait. When asked, give pros/cons per option.
- **Every decision is recorded in `mem:decisions/tech-stack` with ALL options, pros/cons, the choice and why** — not just the outcome.
- Explain the "why" from first principles up front (the user said an earlier explanation wasn't clear enough).
- Never start the next step (OpenSpec proposal, implementation, commits) on an ambiguous reply. "i doubt it" is NOT approval; only clear go-words ("ok … next", "do it", "yes", "A is fine") are.
- Project memories go in **Serena project memories** (`.serena/memories/` in this repo), never global and never in Claude's own memory dir.
- **Code modifications use Serena tools** (find_symbol, replace_symbol_body, insert_after_symbol, replace_content, rename_symbol…), not plain text edits, wherever Serena applies.
- The user's "local stack" = **PersonalCommandCenter** (`~/projects/PersonalCommandCenter/docker-compose.yml`): Postgres, pgAdmin, Traefik (`*.pcc.localhost`), Grafana, Prometheus, gpu-exporter, Ollama, Qdrant, Redis. There is NO AWS LocalStack service. Check there, not ControlCenter.

## Status (2026-12-05)
- Stack decisions 0–7 made; see `mem:decisions/tech-stack`.
- OpenSpec change `phase-0-foundations` created but empty. Next step (only on explicit go): write its proposal.

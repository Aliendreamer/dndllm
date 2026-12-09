# Design

## Context

`dndllm/documents.py` already owns the output schema, the hold-out sets and the file writing. The
steps just before that (building each document) are copied in `dnd`, `cosmere` and `fivetools`
(twice there: sections and entries). See the proposal for why this is worth doing now.

## Goals / Non-Goals

**Goals:** one copy of the shared code; byte-identical outputs.

**Non-Goals:** see "Out of scope" in the proposal.

## Decisions

**D1. Plain functions in `documents.py`, no base class.** The three pipelines read very different
inputs and only meet at the document, so a builder class would be mostly overrides.

- `header_line(system, title, name, qualifier="")` gives `system (qualifier) · title · name`.
- `unique_id(base, used, sep)` gives `base`, then `base<sep>2`, `base<sep>3`, …
- `make_document(header, body, **fields)` computes `text`, `est_tokens` and `sha1`, and checks the
  rest against `SCHEMA`. A missing or unknown field is a `TypeError`; today the parquet writer
  silently stores null for one and drops the other.

**D2. Each system keeps what is really its own.** The rule for what goes in brackets (Cosmere and
5etools: the setting; D&D: the edition), and the id format.

**D3. `dndllm/report.py` returns lines.** `summary_lines(command, docs, out_dir)` and
`missing_lines(missing, what, where)`; each report still puts its own lines together.

**D4. Verified by rebuilding.** All three systems are rebuilt into a temporary folder that starts
with the committed `holdout.json`, before and after; every file and report must have the same
SHA-256. The rebuild before the change already matches the committed files, so the build is
deterministic. Starting from an empty folder would draw different hold-out sets, so it would not
be comparable with the committed data.

## Risks / Trade-offs

- A changed byte in a header or id would change hold-out sets and stale the Q&A reply cache →
  the SHA-256 comparison in D4.

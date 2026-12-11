# Design

## Context

The model is called with `urllib` (`OllamaClient`), which MLflow cannot trace automatically.
Both commands go through `document_pairs`.

## Goals / Non-Goals

**Goals:** see what the model was asked, what it wrote, and why pairs were dropped.

**Non-Goals:** tracing training; changing prompts, checks or the reply cache.

## Decisions

### D1. Manual spans, one trace per document

`document_pairs` is the root span, with `ollama_chat` and `check_reply` under it. One trace per
command was rejected: a full build is about 35,000 documents.

### D2. The config file is the only switch

Both settings or neither. They overwrite MLflow's environment variables, so book text cannot
follow a stray `MLFLOW_TRACKING_URI` to another server. MLflow's own usage reports are
turned off.

### D3. Tracing never stops a run

MLflow sends traces in the background. Retries are shortened so an unreachable server does not
hold up the exit for minutes.

## Risks / Trade-offs

- Book text is stored on the MLflow server → it must be the local one.
- The model is local and has no price, so traces carry token counts but no cost.

# Design

## Context

- `ModelConfig` (`dndllm/model/config.py`): vocab_size, context, layers, width, heads, ff_width; every
  key required (`check_keys`). `ROPE_THETA = 10_000.0` is a module constant used by
  `qwen3.rotary_table` (cos/sin buffers of `context` rows, `persistent=False`, so not in the
  checkpoint) and `export.write_gguf` (`add_rope_freq_base`, `add_context_length(cfg.context)`).
  Tests compare against Hugging Face Qwen3 with `rope_theta=ROPE_THETA`.
- A run's identity (`training/loop.identity`) holds `cfg.result_fields()`, which holds `asdict` of
  the model config under `model`. `checkpoints.model_weights` refuses a starting checkpoint whose
  identity `model` or `tokenizer` differ (`WEIGHTS_IDENTITY`); `run_model` (quiz, Ollama load) uses it
  too. `check_identity` refuses to continue a run whose identity changed.
- Validation (`Trainer`, `loop.py`) scores `eval_windows` held-out windows of `context + 1` tokens
  per source (`spread` over the validation token files) and logs `losses[source]`; general English is
  the share-weighted sum. Attention is `F.scaled_dot_product_attention(is_causal=True)`.
- Token files (uint16): fineweb_edu ≈ 1.75B, cosmopedia ≈ 440M, gutenberg ≈ 280M tokens (whole
  books, the only long documents); game text ≈ 14M (dnd 4.2M, 5etools 8M, cosmere 1.5M), already read
  about 3 times by the stage 2 model. Windows are cut across document ends, which are marked by the
  end-of-text token.
- Stage 2 ran at batch 2 × accumulate 16 × 2,048 = 65,536 tokens per step, about 26,000 tokens/s.

## Goals / Non-Goals

**Goals:** a model of 8,192 tokens from the stage 2 model, proven to use its length, with nothing
lost at 2,048; today's configs, checkpoints and runs unchanged.

**Non-Goals:** tool calls or chat (next change); redoing stage 3; contexts above 8,192; a faster
attention kernel; changing DndMcpAICsharpFun.

## Decisions

### D1. Larger rotary base, continued training (user's choice, approach A)
Raise the base to 500,000 and continue training at 8,192 ("adjusted base frequency", as Llama 3 and
Qwen do). Rejected: position interpolation (B; same cost, usually a little worse), training from
scratch (C; days of GPU). 500,000 is Llama 3's value for 8k; Qwen3 uses 1,000,000 for 32k+.

### D2. `rope_theta` is an optional model config field, default 10,000
Optional so `configs/model/small.yaml` stays valid; saved identities are handled by B2.
`qwen3.rotary_table` and `write_gguf` read it from the
config; the constant stays as the default.

### D3. Weights identity is the shape, not the whole model config
`model_weights` compares the model config without `context` and `rope_theta` (and the tokenizer):
the weights do not depend on them. When they differ, the start report says so (old → new). Applies to
`init_from` only; continuing a run still compares the whole identity. `run_model` keeps comparing the
whole model config against the run's training config (a checkpoint is always rebuilt as its run
trained it).

### D4. Validation extras only when the context is over 2,048
`LONG_FROM = 2048`. With a longer context, each validation also computes:
- **Quarters:** for the general English sources, the per-position losses of the usual validation
  windows (same forward pass, `reduction="none"`), averaged per quarter of the window, combined by the
  general shares like the English score. Logged as `english/q1`..`q4`.
- **At 2,048:** every source re-scored over windows of 2,049 tokens cut from the same validation
  token files (`eval_windows` of them, spread as today). Logged as `<source>@2k` and `english@2k`.
- **Find the number:** see D5. Logged as `passkey`, `passkey/<length>/<depth>`.
A run of 2,048 or less logs exactly what it logs today (spec: short runs unchanged).

### D5. Find-the-number test
Seeded by the run's seed: for lengths 2,000, 4,000 and 8,000 tokens (those that fit the context with
the request) and depths 10%, 50% and 90%, take held-out English text (gutenberg validation tokens,
decoded and re-encoded around the needle) and insert "The secret number is NNNNN." at that depth; end
with "What is the secret number? The secret number is". Passed when the greedy continuation (8 tokens,
`answer`-style, no chat format: this is a base model) starts with the number. Two passages per cell
(18 at 8,192), so it adds well under a minute. This is the standard "passkey" check; it measures
whether far-back text is reachable, not general long-text skill — the quarters do that.

### D6. Memory: measure first, recompute only if needed
At 8,192 × batch 1 a micro-step holds twice the tokens of today's 2,048 × batch 2, so about twice
the activations (attention memory grows with the window, not its square), plus logits
(8,192 × 32,768 floats; see B4 — likely about 3 GB with the float32 loss). Task 1 measures peak memory of one training step
at batch 1. If it is under 7 GB, no change. Otherwise add `recompute: true` to the training config
(activation checkpointing per layer, `torch.utils.checkpoint`, non-reentrant), which does not change
the losses, so it is not part of the identity (like the intervals).

### D7. The run
`configs/model/small-8k.yaml`: the small model with `context: 8192`, `rope_theta: 500000`.
`configs/train/long.yaml`: `init_from` the stage 2 model, `run_dir: runs/long`, batch 1 ×
accumulate 8 (65,536 tokens per step, as stage 2), about 100M tokens (≈ 1,530 steps; at an expected
15,000–20,000 tokens/s, 1.5–2 hours), lr 1e-4 with 100 warmup steps, general sources weighted to long
text (gutenberg 0.5, fineweb_edu 0.35, cosmopedia 0.15), game share 0.1 (≈ 0.7 more reads of the game
text, well under the 3 that started memorizing in stage 2). The tokens per second and final numbers
are set after task 1 measures them.

**Measured 2026-12-14** (task 3.1, compiled, deterministic, batch 1 × accumulate 8 at 8,192): peak
reserved 6.25 GB, about 12,000 tokens/s (5.4 s a step; the first, compiling, 61 s). No recompute
needed. 100M tokens ≈ 1,526 steps ≈ 2.3 hours.

## Builder check (my calls)

- **B1 Game validation at 8,192 is thin:** held-out game text gives only 3 (cosmere), 9 (dnd) and 19
  (5etools) windows of 8,193 tokens. The `_2k` scores (64 windows of 2,049, `Windows(files, 2048)`
  spread as today, so not sub-windows of the 8k ones) are the like-for-like numbers with stage 2; the
  8k game scores are shown with their window count. The spec says "the same held-out files", not the
  same tokens.
- **B2 Identity:** `rope_theta` is always in a run's identity; a checkpoint saved before the
  setting gets the old base (10,000) when it is read (`checkpoints.load`), the one place the old
  default is filled in. Old runs continue; old stage 3 checkpoints still quiz and load. (Simplify
  review: first written as "left out when default" plus "filled in when compared", two places.)
- **B3 Weights for `init_from` only:** `model_weights` gets a `shape_only` flag used by `_start_from`;
  it diffs field by field and names each differing field (vocab_size, layers, ...); it returns the
  saved model config too, for the start report (old → new context and base). `run_model` keeps the
  whole-config rule.
- **B4 Memory:** deterministic mode may make attention use a kernel that holds the full 8,192² score
  matrix (about 1.6 GB per layer in bf16), and the float32 loss on 8,192 × 32,768 logits is about
  3 GB with its gradient. So D6's estimate is optimistic; task 3.1 measures `max_memory_reserved`
  (what `gpu_gb` shows) and decides. Possible fixes, in order: recompute per layer; the loss computed
  in chunks of positions; a non-deterministic attention kernel only if both fail (a user decision,
  since exact resume depends on it). `recompute` is a shown setting, not part of the identity.
- **B5 Find the number:** source is gutenberg's validation tokens; refused naming the source when the
  config has no gutenberg. Passages are cut between end-of-text tokens (no document joins inside),
  the needle sentence and request are tokenized and inserted at 10/50/90% depth; the passage is sized
  so passage + request + 8 answer tokens fit the context (lengths that cannot fit are skipped). Pass:
  the stripped continuation starts with the number. The base model may not follow the "secret number"
  pattern at all: the step-0 result at 2,000 tokens is the baseline, and the goal for the run is that
  8,000 scores about as well as 2,000. Tested on a tiny model with context 512 for the fitting rule.
- **B6 Logging:** the long-context results are a separate row kind `long` (log, screen, MLflow), not
  inside `losses`, so `held_out/*` is unchanged. Names avoid `@`: `english_q1`..`q4`,
  `<source>_2k`, `english_2k`, `passkey`, `passkey_<length>_<depth>`.
- **B7 Quarters only for text windows;** a pairs run with a long context skips them. They need a
  per-position loss (one forward, `reduction="none"`) next to the existing score.
- **B8** `configs/train/long.yaml` copies `sample_prompts`, `sample_tokens` and the MLflow settings
  of `domain.yaml`.

## Risks / Trade-offs

- **Gutenberg's English is old-fashioned:** half the long-context run is 19th-century prose. The
  2,048 scores of fineweb/cosmopedia show if modern English suffers; if it does, lower its share.
- **Few long documents in the game text:** game documents are short (median ≈ 250 tokens), so the
  model learns long range mostly from books. The tool-call change trains on real 8k conversations.
- **The find-the-number test is easy to pass by luck only if the number leaks:** numbers are five
  digits from the seed and never appear in the passage text.
- **Speed:** attention's cost grows with the window; the run may be slower than estimated, measured in
  task 1.
- **Quiz and Ollama:** a long-context checkpoint is quizzed and loaded as any other (its train config
  gives the 8k model); Ollama's `num_ctx` already comes from the config.

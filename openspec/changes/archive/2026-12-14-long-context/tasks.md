# Tasks

## 1. Rotary base in the model config (spec language-model)

- [x] 1.1 `ModelConfig.rope_theta` (optional, default 10,000; refused when not a number above 1).
  Verify config tests, including a config without it.
- [x] 1.2 `rotary_table` and `write_gguf` use the config's base. Verify the Hugging Face comparison
  test at a non-default base and the export test reading `rope.freq_base` and the context length.
- [x] 1.3 Identity leaves `rope_theta` out when it is the default. Verify an identity saved before the
  field still matches (continue test).

## 2. Start a longer model from a shorter one (spec pretraining)

- [x] 2.1 `model_weights` compares the shape (without context and rotary base) and the tokenizer;
  the start report names old → new context and base. Verify: longer context starts; another width or
  tokenizer is refused naming it.

## 3. Memory and speed

- [x] 3.1 Measure on the GPU (user's or a short run of mine, under a few minutes): peak memory and
  tokens/s of training steps at 8,192 × batch 1. If over 7 GB, add `recompute` (D6) with a test that
  losses are unchanged with it on. Write the numbers into design D7 and `configs/train/long.yaml`.

## 4. Long-context validation (spec long-context)

- [x] 4.1 Quarters of the English score. Verify: four scores whose share-weighted mean equals the
  English score; none for a 2,048 run.
- [x] 4.2 Scores at 2,048 for every source. Verify on a tiny long model: same text, windows of 2,049.
- [x] 4.3 Find-the-number test (D5). Verify: repeatable, fits the context, number not in the text,
  a model that copies the number passes (stub), results per depth and length.
- [x] 4.4 Screen, run log and MLflow show the new scores; a 2,048 run shows exactly today's. Verify
  with the fake tracker.

## 5. Configs and docs

- [x] 5.1 `configs/model/small-8k.yaml`, `configs/train/long.yaml` (D7). Verify they load, and a dry
  start reports 2,048 → 8,192 and 10,000 → 500,000.
- [x] 5.2 README (long-context run, what to watch), ROADMAP (step 1 of 3 toward the app). Verify by reading.
- [x] 5.3 `uv run ruff check`, `uv run pytest` green; `openspec validate --strict`.

## 6. The run (user's GPU)

- [x] 6.1 The user runs `configs/train/long.yaml`; the chosen checkpoint is backed up to
  `~/projects/dndllm-weights/long/`. Verify: quarters level, 2,048 scores near stage 2's, find-the-number
  well above chance at 8,000.

# Notes

## Ollama check, 2026-12-10 (PCC Ollama 0.40.19)

- **PASS**: same replies and token ids for all 6 prompts; about 25 s in all. The test model was
  deleted.
- The first version of the check failed 1 of 6 prompts because it read Ollama's `context` as the
  ids it generated. Ollama tokenizes prompt and reply again to make them; the text was the same.
  The check now compares text, and token ids of the whole text.
- The check was tried on broken exports: a wrong rotary base and a wrong split rule each differ on
  3 of 6 prompts. Swapping the q and k norms differs on none, because they scale the same product
  (the export test, which compares every weight, catches it).

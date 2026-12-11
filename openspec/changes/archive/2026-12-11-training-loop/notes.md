# Notes

## Speed and memory on the GPU (2026-12-11, RTX 5070 Laptop, full 124M model, compiled)

| Batch | Speed | GPU memory |
|---|---|---|
| 2 windows | 30,000 tokens/s | 4.3 GB |
| 4 windows | 31,600 tokens/s | 6.2 GB |
| 8 windows | did not finish 6 steps in 150 s | over 8 GB |

About 2.9 GB of the 8 GB was already in use by other programs. Batch 2 is nearly as fast and leaves
room, so the config uses 2.

## Stop and continue on the GPU

First run (60 steps, Ctrl-C at 24): stopping, saving and continuing worked, but losses differed by up
to 0.028, starting at step 2, before any stop. Cause: Flash Attention's backward pass is not
repeatable by default. Fixed by design D6 (26,600 tokens/s with it, 26,500 without, on one batch).

Rerun with the fix: all 60 losses, every held-out score and the final weights are identical. Speed
was about 25,500 tokens/s and memory up to 5.1 GB, against about 29,000 tokens/s without the fix on
the same test, so repeatable math seems to cost about 10% (one slow stretch at 16,000 tokens/s in
the first run is unexplained). The 2.5B-token run would take about 27 hours.

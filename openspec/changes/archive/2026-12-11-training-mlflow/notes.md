# GPU test, 2026-12-11

The shipped config with `eval_steps: 20`, to step 50, then continued to step 70. MLflow was stopped
for about 40 seconds at the start.

- Sent: steps 1–70 and validations 0, 20, 40, 60, each once, in one MLflow run; four text files.
- MLflow down: one line on the screen, training went on, the missing numbers followed.
- Speed: 25,500 tokens/s at first, about 20,700 in steps 16–50, 24,900 after continuing. The
  charts were on throughout, so they do not explain the dip; its cause is unknown.
- Sample text: 12–16 s per validation (design D4 expected a few seconds). At the shipped
  `eval_steps: 500` that is about 1% of the time, 18 minutes of the whole run.
- GPU memory: 5.14 GB at most (4.73 GB in the runs without sample text).

# Proposal: choose the tool, admit not finding it

## Why

After change `tool-calls` the model writes valid tool calls and answers 79% of the held-out
conversations, but it is not ready for the app:

- It answers 1 of 6 rules questions and 1 of 4 about made-up names; for the others it invents.
- It searches entities for nearly everything: "same tool" is 90%, and always saying
  `search_entities` would give 85%.
- The score is too kind. A fact anywhere in the answer passes, also after a wrong one ("Bael's
  Strength is **17**", with STR 24 quoted below). Counted strictly, step 500 has 73%.
- 6 rules questions and 4 made-up names are too few to judge by.

## What Changes

- **Stricter answer score:** an answer that states another value before the right one fails, and
  an answer about a made-up name must say early that it was not found. The same rule leaves
  Ministral's own muddled answers out of the training conversations.
- **Right tool:** the check also scores whether the first tool fits the kind of question, and gives
  all scores per kind of question.
- **A third set of 400 questions:** 150 about rules, 150 about made-up names, 100 in pairs that
  look alike but need different tools. One in five is held out, about 60 to 70 conversations.
- **Cleaner tool lessons:** a rules, crafting or list conversation that Ministral began with an
  unfitting tool is not trained on.
- **Training again** from the long-context model on all conversations, the rules and look-alike
  ones read twice as often, and with more ordinary text (30% instead of 20%) for the long-text
  skill. The find-the-number test gets three times as many passages, so it can be trusted.

## What decides

Set before the run, on the held-out conversations with the stricter score:

| | Step 500 today | Good enough for step 3 |
|---|---|---|
| Rules answered | 1 of 6 | at least 50% |
| Made-up names admitted | 1 of 4 | at least 70% |
| Right tool for rules questions | 1 of 6 | at least 80% |
| Facts answered | 41 of 50 (82%) | not under 80% |

If rules or made-up names stay under these, the next step is a bigger model or a smaller job for it
in the app, not a third round of questions.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `tool-chat`: the stricter answer score, the right-tool score and scores per kind, the third
  question set, which conversations are trained on.
- `instruction-tuning`: kinds of tool conversations that are read more often.

## Impact

- Changed: `dndllm/toolchat/` (`check.py`, `build.py`, `extra.py`, `questions.py`, `config.py`), a
  new `dndllm/toolchat/score.py`, `dndllm/training/` (`toolchat.py`, `config.py`, `long.py`), tests.
- New: `configs/toolchat/choice.yaml`, `data/toolchat/rules-2.yaml` (under the existing git-crypt
  rule), `configs/train/tool-choice.yaml`, batches 15 to 22.
- Unchanged: batches 1 to 14, their recordings and reports; the DndMcpAICsharpFun repository.
- GPU: recording about 65 minutes (8 batches), training about 1¼ hours with its checks. Both are
  started only after the user agrees.

## Not in this change

- The model inside the app, and answers from the results of its own calls (step 3).
- A bigger model; the app's 124 eval questions, which stay unseen.

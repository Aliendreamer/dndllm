# Tasks

Tests first throughout; `uv run ruff check`, `uv run pytest` and
`openspec validate tool-choice --strict` stay green.

## 1. Stricter score
- [x] 1.1 `toolchat/score.py`: first number, first word of a fixed list, early "not found" (C1)
- [x] 1.2 Run it over Ministral's passing answers, read every one it fails, at most 3% (C2)
- [x] 1.3 The check uses it, keeps the app's rule next to it, and scores the right tool and each kind (C4)
- [x] 1.4 Score step 250 and 500 again from their saved answers; note the numbers in the design

## 2. Conversations
- [x] 2.1 `build`: `kind` column; leave out training answers that fail the strict score and wrong starts, counted (C3, C5)
- [x] 2.2 Build again from batches 1 to 14 and compare the counts

## 3. Third question set
- [x] 3.1 `extra` takes a list of files, every kind optional, its own held-out share; batches 1 to 14 unchanged (C6, C7)
- [x] 3.2 Made-up names from name parts, refused when a book has them
- [x] 3.3 Look-alike pairs, held out together
- [x] 3.4 Write `choice.yaml` and 150 rules questions in `rules-2.yaml`; write batches 15 to 22

## 4. Training
- [x] 4.1 `toolchat_repeat` per kind (C8)
- [x] 4.2 Six passages per length and depth in the find-the-number test (C9)
- [x] 4.3 `configs/train/tool-choice.yaml`

## 5. Finish the code
- [x] 5.1 README, ROADMAP
- [x] 5.2 Simplify, code review, all gates

## 6. GPU, each after the user agrees
- [x] 6.1 Record batch 15, read its report, then batches 16 to 22 (about 65 minutes together)
- [x] 6.2 Build; set the number of steps (C11)
- [ ] 6.3 Train (about 1¼ hours)
- [ ] 6.4 Check the best checkpoint and the old step 500 on all held-out conversations, compare with the proposal's limits, back up off the repo, report

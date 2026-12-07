# Notes

## 5.2 Source loading on the real data (2026-12-07, no model calls)

`load_sources(configs/qa.yaml)` and `prompt_for` over every training and quiz document:

| Input | Prompt | Documents | Pairs asked (150/1/6) |
| --- | --- | ---: | ---: |
| dnd | player | 14,835 | 28,938 |
| cosmere | player | 3,282 | 7,748 |
| cosmere | adventure | 1,075 | 2,734 |
| dnd_5etools | player | 3,330 | 8,390 |
| dnd_5etools | adventure | 16,136 | 37,545 |

- 5etools by book kind: adventure 16,136, setting 1,615, supplement 962, extra 753.
- Document tokens: dnd 4.37M, cosmere 1.65M, dnd_5etools 7.15M.
- 92 adventure titles; the longest is "Tales from the Yawning Portal: The Hidden Shrine of
  Tamoachan" (a compilation chapter with its own configured title). Watch its title drops.
- Pilot samples (seed 1234, 50): `--source dnd_5etools` gives 30 adventure + 20 other (setting 9,
  extra 6, supplement 5) from 50 different books; the default gives cosmere 17, dnd 17,
  dnd_5etools 16.

## Calls made while applying

- **One-input pilot, any input:** `--source` splits 3/5 adventure and 2/5 the rest whenever the
  input has both (so `--source cosmere` does too); an input with only one kind gets all of its
  sample from it. Within each part the sample is round-robin over books. A group short of
  documents leaves its share to the others (topped up from the rest of the ranked sample). `run_pilot` filters the input once, and
  `pilot_sample` sees one input and samples it that way. `--source` choices are
  fixed (`dnd`, `cosmere`, `dnd_5etools`, `qa.config.INPUTS`), so argparse rejects an unknown name
  before any config is read.
- **`Prompt` carries the count:** `prompt_for(doc, count)` returns the version, count, system text
  and the title to check, so `model_reply` and the check use the same choice.
- **Pilot file header** now shows the book kind: `[system · book kind · type]`.
- **cspell:** added the real names (Vallaki, Greyhawk), the roadmap's ISTA and Unsloth, the British
  "generalise" forms and the README's earlier "Morty"; invented fixture names go in the fixture
  file's `cspell:ignore`.

## Simplify pass

Four reviewers (reuse, simplification, efficiency, altitude).

- **Fixed:**
  - `pilot_sample` is one path: groups with shares, then round-robin. The source filter happens
    once, in `run_pilot`, and spare shares are topped up from the rest of the sample.
  - The Q&A fixtures build their 5etools config with `fivetools_fixtures.make_raw`.
- **Skipped:**
  - Moving the title check onto `Prompt` (D4 puts it in `check_reply`).
  - Building the prompt text only on a cache miss (about 1 to 2 s over a full cached rebuild).
  - Filtering validation rows in Arrow (unchanged code; about 1 s per run).
  - The lazy `INPUTS` import in the CLI, which is cheap.
  - Dropping `system_prompt`, which is the player prompt that the pinned test uses.

## Code review

No critical or important findings.

- **Fixed:** a short group could leave the sample under `size`. The sample is now topped up from
  the remaining ranked documents (test `test_a_short_group_leaves_its_share_to_the_next`).
- **Not a bug:** "the title is not in the cache key". It is: the document text, which is in the
  key, starts with the header line `… · <book title> · …`, so a changed title asks again.
- **For the pilot:** long titles with subtitles ("Waterdeep: Dungeon of the Mad Mage") may be
  shortened by the model. Read the title drops per book; if they are high, shorten titles in the
  5etools config (a follow-up).

## 5.3 Pilot, `--source dnd_5etools` (2026-12-07, seed 1234, 50 documents)

| Prompt | Documents | Kept | Dropped |
| --- | ---: | ---: | --- |
| adventure-1 | 30 adventure | 48 | 19: missing quote 14, unsupported fact 5 |
| adventure-2 | 30 adventure | 54 | 13: missing quote 11, unsupported fact 2 |
| player 4 (both runs, cached) | 20 other | 45 | 9: missing quote 6, invented number 2, unsupported fact 1 |

- **Title drops: 0** in both runs, also for the long compilation titles ("Tales from the Yawning
  Portal: The Forge of Fury"). The model writes titles in `*…*`, which `normalise` strips. No short
  titles needed.
- **Speed:** adventure-1 52 tok/s, 6.2 s per document, full 5etools input about 29 h;
  adventure-2 50 tok/s, 6.7 s, about 32 h (rough: from 30 to 50 asked documents).
- **adventure-1 leak:** the rule's example "area K20" was copied into 4 documents with no area
  labels (Forge of Fury "41. Kitchens", A Verdant Tomb, The Will of Orcus, Tomb of Horrors); 3 of
  those pairs were kept, because `_NUMBER` skips digits after a letter. Fixed twice:
  - adventure-2 drops the example and says to name places, areas and people exactly as the
    document writes them. No "K20" in the rerun.
  - The question check treats area labels (`[A-Z]+\d+[a-z]?`) like numbers (spec scenario added).
- **Counting in words:** an adventure-2 pair added up "three trunks … in each wing, totaling six";
  the number check saw digits only.
  - adventure-3 ("do not calculate, count or add up … in digits or in words"): 51 kept, 16
    dropped (missing quote 13, unsupported fact 2, invented number 1), 6.1 s per document, about
    29 h. The same answer became "Eleven monks sleep here" (twelve beds minus the hierarch).
  - 6 of 96 kept pairs had number words missing from their text; most were digits written out
    ("twenty-five gold pieces" for 25 gp), one was counted (eleven), one an ordinal ("the fourth
    adventure").
  - The answer check now reads number words as values (words or digits must be in the text). With
    it: adventure 50 kept, 17 dropped (missing quote 13, unsupported fact 3, invented number 1);
    only the "eleven" pair was newly dropped. Ordinals stay unchecked.
- **The user accepted adventure-3 with the number-word check.**
- **Seen, not fixed:** the player prompt's recipe question without its subject
  ("How many tablespoons of melted butter does the recipe call for?") is out of scope.

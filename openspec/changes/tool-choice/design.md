# Design

## Context

Step 500 of `runs/toolchat` (tool-calls design B19) answers questions about named things and
little else. 552 conversations trained it: about 400 about facts, 69 about made-up names, 45 about
rules, 32 about crafting, 7 lists. Of the 45 rules conversations, 13 begin with an entity search,
so even the rules lessons teach the wrong first step in three of ten cases.

Tried on saved answers while planning (no GPU): the stricter score below fails 4 of step 500's 45
passing fact answers, all 4 wrong on reading, and 12 of Ministral's 449. Most of those 12 are poor
answers too (asked for a Dao's AC, the answer gives its attack bonus).

## Goals / Non-Goals

**Goals:** a score to trust; the limits in the proposal reached, or a clear "this model is too
small"; no change to what was recorded before.

**Non-Goals:** the model inside the app; answering from the results of its own calls; general
checking of everything an answer says.

## Decisions

- **C1. Stricter score, on top of the app's.** `fact_match` stays the app's rule. A new
  `toolchat/score.py` needs that rule to pass and adds, by what was asked:
  - a number (AC, hit points, CR, ability scores, level, speed, weight, price): the first number of
    the answer must be the right one, after taking out quotes, editions, page numbers and the
    thing's own name; dice like 10d12 are skipped;
  - one of a fixed list (school, size, creature type, alignment, rarity, damage type): the first
    word of that list must be a right one, unless it is denied ("not a beast") or is the plural of
    a game term ("Dungeons & Dragons");
  - a made-up name: the first two sentences say it was not found, in a phrase of the app's list or
    another ("did not return", "isn't listed", "do not include"); one of the app's must still be
    somewhere in the answer;
  - everything else (rules, crafting, lists, duration, casting time, …): the app's rule alone.

  It looks at the first value only, so it misses a contradiction further on. For the rules it adds
  nothing, so the facts of our rules questions must themselves rule out the opposite answer: they
  ask "which" or "what happens" rather than yes or no, or exclude a "not" before the word.
  Alternative: a model
  as judge; rejected, it costs GPU time and is not repeatable.
  Scored again from the saved answers: step 250 39 of 62 (63%), step 500 45 of 62 (73%; facts 41
  of 50, crafting 2 of 2, rules 1 of 6, made-up names 1 of 4).
- **C2. The score is tested on Ministral.** Over its passing fact answers the strict score
  may fail at most 3%, each one read by hand. More means the rule is wrong, not Ministral. The
  final rule fails 6 of 449 (1.3%).
- **C3. It also cleans the training data.** `build` leaves out passed training answers that fail
  it. Held-out conversations stay: their question is still good.
- **C4. Right tool.** Fitting first tools per kind: rules `ask_rules`, `search_dnd`; crafting
  `calculate_crafting`; lists `list_entities`; facts and made-up names `search_entities`,
  `get_entity`, `search_dnd`. "Same tool" stays in the report but no longer decides: Ministral
  itself often starts wrong.
- **C5. Wrong starts are not trained on.** A training conversation whose first tool does not fit
  its kind is left out. Alternative: cut the first call out of the conversation; rejected, the
  answer may lean on what that call returned.
- **C6. A third set, written like the second.** `extra` in `questions.yaml` becomes a list of
  files, each with any of the kinds; the new one is `choice.yaml`. A topic an earlier set asked
  about stays in that set, training or held out. The sets are written in order
  from one random generator, so batches 1 to 14 stay byte for byte the same.
  - **150 rules:** new questions of ours in `rules-2.yaml`, from rule and condition texts not used
    yet, checked against the text as before.
  - **150 made-up names:** put together from two lists of name parts in `choice.yaml`, over the
    same kinds of fact, and refused if any book has the name. About a third differ from a real name
    in one word ("Adult Copperglass Dragon"), because there the search returns something close.
    Names with the same invented word are held out together, or the word gives the answer away.
  - **100 look-alikes, as 50 pairs held out together:** 20 times a shop price (entity search) next
    to a crafting cost (calculator), 30 times a rule next to a thing with a like name ("How does
    grappling work?", "What is the prerequisite for the feat Grappler?"). The things are not among
    those the pairs hold out, so the model may have read their facts: these questions measure the
    choice of the tool, not knowledge.
  - A crafting question always states the price. In the second set all 15 failures for wrong tool
    data were questions that left the price for the app to look up.
- **C7. One in five of the new set is held out** (the first two sets: one in ten), about 80
  questions and, at the pass rates so far, 60 to 70 conversations.
- **C8. Rare kinds are read more often.** The conversations file gets a `kind` column, and
  `toolchat_repeat: {rules: 2, choice: 2}` in the training config puts those in twice per pass.
  Twice, not more: repeating few texts often makes a model recite them.
- **C9. More ordinary text.** Shares 50% tool conversations, 20% pairs, 30% text (was 50/30/20).
  The pairs score stopped improving after step 125. Finding the number fell from 72% to 56%, but
  that is 3 of 18 passages and may be partly chance, so `PER_CELL` goes from 2 to 6 (54 passages).
  Not trained on that test itself: then it would measure nothing.
- **C10. From the long-context model again,** not from step 500: step 500 has learned from the
  conversations that C3 and C5 take out. Step 0 of the run also gives the long-context model's
  score on the 54 passages.
- **C11. Length of the run.** The build gives 761 training conversations, rules and look-alikes
  read twice, in 844 windows (211 steps a pass). Three passes: 625 steps, with a check every 125.
  133 conversations are held out.

## Risks / Trade-offs

- Ministral may fail many look-alikes, as with lists → batch 15 holds all kinds and is read before
  the other seven are recorded.
- A third round may hit the limit of the model's size → the limits in the proposal are set
  beforehand, and the run ends with that decision.
- The old and new scores cannot be compared → step 500 is scored again with the new rules from its
  saved answers, and on the new held-out conversations with the GPU.
- "Admits not finding it" may spread to real names → the facts score must not fall under 80%.

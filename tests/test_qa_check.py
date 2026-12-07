# cspell:ignore Tavren Iselle Velmoor Stonekin
import json

from dndllm.qa.check import check_reply, contains, drop_counts, normalise, unsupported, word_number

TEXT = (
    "Cosmere (Stormlight) · Alpha Handbook · Gaining Advantage\n\n"
    "When you spend 2 focus before a test, you gain an advantage on it.\n"
    "A character with Stormlight can heal 1d4 health at the start of each round.\n"
    "Tavren used this trick in the chasms of the Broken Fields — twice."
)


def _check(text, reply):
    kept, rejected = check_reply(text, reply)
    return kept, drop_counts(rejected)


def _reply(*pairs):
    return json.dumps(
        {"pairs": [dict(zip(("question", "answer", "quote"), p, strict=True)) for p in pairs]}
    )


GOOD = (
    "How much focus does gaining an advantage cost?",
    "You spend 2 focus before a test to gain an advantage on it.",
    "When you spend 2 focus before a test, you gain an advantage on it.",
)


def test_a_supported_pair_is_kept():
    kept, drops = _check(TEXT, _reply(GOOD))
    assert kept == [dict(zip(("question", "answer", "quote"), GOOD, strict=True))]
    assert not drops


def test_quote_matches_across_quotes_dashes_line_breaks_and_end_punctuation():
    quote = "Tavren used this trick in the chasms\nof the Broken Fields – twice"
    pair = ("Who used the trick in the chasms?", "Tavren used it in the Broken Fields.", quote)
    kept, drops = _check(TEXT.replace("Tavren used", "Tavren’s squad used"), _reply(pair))
    assert drops == {"missing quote": 1}  # the words differ: not the same sentence
    kept, drops = _check(TEXT, _reply(pair))
    assert len(kept) == 1 and not drops


def test_drop_reasons():
    invented_quote = (GOOD[0] + " (2)", GOOD[1], "Spending focus always grants two advantages.")
    invented_number = (
        "How much can Stormlight heal?",
        "It heals 3 health each round.",
        TEXT.split("\n")[3],
    )
    invented_dice = (
        "How much can Stormlight heal?",
        "It heals 2d6 health each round.",
        TEXT.split("\n")[3],
    )
    invented_name = (
        "Who used the trick?",
        "It was Iselle who used it in the chasms.",
        TEXT.split("\n")[4],
    )
    empty = ("", "An answer.", TEXT.split("\n")[3])
    kept, drops = _check(
        TEXT,
        _reply(GOOD, GOOD, invented_quote, invented_number, invented_dice, invented_name, empty),
    )
    assert len(kept) == 1
    assert drops == {
        "duplicate question": 1,
        "missing quote": 1,
        "unsupported fact": 3,
        "empty": 1,
    }


def test_sentence_initial_and_common_capitals_are_not_names():
    pair = (
        "When does Stormlight healing happen?",
        "Yes. The healing happens at the start of each round. It uses 1d4.",
        TEXT.split("\n")[3],
    )
    kept, drops = _check(TEXT, _reply(pair))
    assert len(kept) == 1, drops


def test_unreadable_replies_are_one_bad_reply():
    for raw in ("not json", "[]", '{"pairs": "x"}', '{"other": []}'):
        assert _check(TEXT, raw) == ([], {"bad reply": 1})
    kept, drops = _check(TEXT, json.dumps({"pairs": [GOOD[0], {"question": 1}]}))
    assert kept == [] and drops == {"bad reply": 2}


def test_normalise():
    assert normalise("a “b”  c­–d\n 2d8 + 4") == 'a "b" c-d 2d8+4'


def test_rejected_pairs_are_collected_with_their_reason():
    bad = ("Q?", "It heals 3 health.", TEXT.split("\n")[3])
    _, rejected = check_reply(TEXT, _reply(GOOD, bad))
    assert rejected == [
        ("unsupported fact", dict(zip(("question", "answer", "quote"), bad, strict=True)))
    ]
    assert check_reply(TEXT, "nonsense") == ([], [("bad reply", "nonsense")])


def _kept(text, quote):
    reply = _reply(("Q?", "You gain an advantage on it.", quote))
    return _check(text, reply)[0] != []


def test_a_quote_shortened_with_an_ellipsis_is_kept_when_every_piece_is_in_the_text():
    assert _kept(TEXT, "When you spend 2 focus ... you gain an advantage on it.")
    assert _kept(TEXT, "When you spend 2 focus… you gain an advantage on it.")
    assert not _kept(TEXT, "When you spend 2 focus ... you lose the test entirely.")
    assert not _kept(TEXT, "a test ... on it")  # pieces too short to prove anything


def test_markup_asterisks_in_the_text_do_not_block_a_quote():
    marked = TEXT.replace("gain an advantage", "gain an *advantage*")
    assert _kept(marked, "When you spend 2 focus before a test, you gain an advantage on it.")


def test_a_question_that_invents_numbers_is_dropped():
    invented = ("My character spends 5 focus. Do I gain an advantage?", *GOOD[1:])
    named = ("My character Mira spends 2 focus. Does she gain an advantage?", *GOOD[1:])
    kept, drops = _check(TEXT, _reply(invented, named))
    assert [k["question"] for k in kept] == [named[0]]
    assert drops == {"invented number in question": 1}


def test_a_quote_of_one_or_two_words_proves_nothing():
    assert not _kept(TEXT, "advantage")
    assert not _kept(TEXT, "gain an")


def test_a_number_does_not_match_inside_a_decimal():
    assert not contains(normalise("It weighs 1.5 lb."), "5")
    assert not contains(normalise("It weighs 1.5 lb."), "1")
    assert contains(normalise("It reaches level 5."), "5")
    assert contains(normalise("It deals 2d8+5 damage."), "5")


# An invented passage; the title is only a name for the check.
ADVENTURE = (
    "D&D 5e (Ravenloft) · Curse of Strahd · Vallaki\n\n"
    "The town of Vallaki is ruled by its burgomaster from the old town hall."
)
RULER = ("The burgomaster rules it.", "The town of Vallaki is ruled by its burgomaster")


def _adventure(*questions, title="Curse of Strahd"):
    reply = _reply(*((q, *RULER) for q in questions))
    kept, rejected = check_reply(ADVENTURE, reply, title=title)
    return [k["question"] for k in kept], drop_counts(rejected)


def test_an_adventure_question_without_the_title_is_dropped():
    kept, drops = _adventure("Who rules Vallaki?", "Who rules Vallaki in curse of strahd?")
    assert kept == ["Who rules Vallaki in curse of strahd?"]  # case ignored
    assert drops == {"question without the adventure's title": 1}


def test_the_title_check_comes_before_the_quote_check():
    reply = _reply(("Who rules Vallaki?", "The burgomaster.", "An invented sentence here."))
    _, rejected = check_reply(ADVENTURE, reply, title="Curse of Strahd")
    assert drop_counts(rejected) == {"question without the adventure's title": 1}


def test_without_a_title_no_question_is_checked_for_one():
    assert _adventure("Who rules Vallaki?", title=None)[0] == ["Who rules Vallaki?"]


def test_a_question_that_invents_an_area_label_is_dropped():
    text = ADVENTURE + "\nK20. Kitchens. The cook of the burgomaster works here all day."
    cook = ("The cook.", "The cook of the burgomaster works here all day.")
    found = "In Curse of Strahd, who works in area K20?"
    invented = "In Curse of Strahd, who works in area K21?"  # the text has no area K21
    reply = _reply((found, *cook), (invented, *cook))
    kept, rejected = check_reply(text, reply, title="Curse of Strahd")
    assert [k["question"] for k in kept] == [found]
    assert drop_counts(rejected) == {"invented number in question": 1}


DORMITORY = normalise(
    "Each wing contains three bunk beds (so there are twelve beds in all). All the monks except "
    "the hierarch sleep here. The bracelet is worth 25 gp; the gems are worth 250 gp in total."
)


def test_number_words_are_read_as_numbers():
    assert word_number("eleven") == 11
    assert word_number("twenty-five") == 25
    assert word_number("two hundred and fifty") == 250
    assert word_number("Three Thousand Four Hundred") == 3400


def test_an_answer_that_counts_in_words_is_unsupported():
    assert unsupported(DORMITORY, "Eleven monks sleep here, all but the hierarch.") == ["Eleven"]


def test_number_words_match_the_text_in_words_or_digits():
    assert unsupported(DORMITORY, "There are twelve beds, three in each bunk row.") == []
    assert unsupported(DORMITORY, "The bracelet is worth twenty-five gold pieces.") == []
    assert unsupported(DORMITORY, "The gems are worth two hundred fifty gold pieces.") == []
    assert unsupported(DORMITORY, "Each wing holds three beds and twelve in all.") == []


def test_one_alone_is_a_pronoun_not_a_number():
    assert unsupported(DORMITORY, "Every monk but one sleeps here, the hierarch.") == []

# cspell:ignore Tavren Iselle Velmoor Stonekin
import json

from dndllm.qa.check import check_reply, contains, drop_counts, normalise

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

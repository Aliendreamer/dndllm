"""Matching pairs against their document (spec: Quote-backed check; design D5).

Text and phrases are compared after the same normalisation: NFKC, straight quotes, one kind of
dash, no soft hyphens, single spaces, and no spaces around `+ - /` (so "2d8 + 4" matches
"2d8+4"). A phrase matches case-insensitively and only as whole words.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from functools import lru_cache

_QUOTES = str.maketrans({"‘": "'", "’": "'", "‚": "'", "“": '"', "”": '"', "„": '"'})
_DASHES = re.compile(r"[‐‑‒–—―−]")
_SPACES = re.compile(r"\s+")
_OPERATOR = re.compile(r"\s*([+\-/])\s*")

# Every reason a pair can be dropped, in report order (spec: Build report).
BAD_REPLY, EMPTY, MISSING_QUOTE = "bad reply", "empty", "missing quote"
MISSING_TITLE = "question without the adventure's title"
INVENTED_NUMBER, UNSUPPORTED_FACT = "invented number in question", "unsupported fact"
DUPLICATE_QUESTION = "duplicate question"
VALUE_NOT_IN_TEXT, UNPARSED_FIELD = "value not in text", "unparsed field"  # template pairs
DROP_REASONS = (
    BAD_REPLY,
    EMPTY,
    MISSING_TITLE,
    MISSING_QUOTE,
    INVENTED_NUMBER,
    UNSUPPORTED_FACT,
    DUPLICATE_QUESTION,
    VALUE_NOT_IN_TEXT,
    UNPARSED_FIELD,
)

Rejected = list[tuple[str, object]]  # (reason, the dropped pair or reply)


@lru_cache(maxsize=4096)  # a document's text is normalised by templates and the check alike
def normalise(text: str) -> str:
    # soft hyphens and markup asterisks (*emphasis*) are not words
    text = unicodedata.normalize("NFKC", text).translate(_QUOTES).replace("\xad", "")
    text = text.replace("*", "")
    return _OPERATOR.sub(r"\1", _SPACES.sub(" ", _DASHES.sub("-", text))).strip()


def contains(normalised_text: str, phrase: str) -> bool:
    """Whether the phrase appears in the (already normalised) text as whole words."""
    pattern = _whole_words(normalise(phrase))
    return pattern is not None and pattern.search(normalised_text) is not None


@lru_cache(maxsize=16384)  # phrases are mostly unique: too many for `re`'s own cache
def _whole_words(phrase: str) -> re.Pattern | None:
    # whole words; a number also never matches inside a decimal ("5" in "1.5")
    if not phrase:
        return None
    return re.compile(r"(?<!\w)(?<!\d\.)" + re.escape(phrase) + r"(?!\w)(?!\.\d)", re.I)


# ---- the quote-backed check ------------------------------------------------------------------

_DICE = re.compile(r"(?<!\w)\d*d\d+(?:[+-]\d+)?(?!\w)")
_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*")
_LABEL = re.compile(r"(?<![\w'])[A-Z]+\d+[a-z]?(?!\w)")  # area labels: "K20", "M12a"
_CAPITAL = re.compile(r"(?<![\w'])[A-Z][\w']*")
_SENTENCE_START = re.compile(r"(?:^|[.!?:;]\s+|\(\s*|\"\s*)$")
# capitalised words that are not names even mid-sentence
COMMON = frozenset(
    [
        "I",
        "A",
        "An",
        "The",
        "This",
        "That",
        "These",
        "Those",
        "It",
        "Its",
        "You",
        "Your",
        "Yes",
        "No",
        "If",
        "When",
        "In",
        "On",
        "At",
        "Each",
        "Every",
    ]
)


def _names(answer: str) -> list[str]:
    """Capitalised words that are not the first word of a sentence and not common words."""
    names = []
    for match in _CAPITAL.finditer(answer):
        word = match.group().removesuffix("'s").rstrip("'")
        if word in COMMON or _SENTENCE_START.search(answer[: match.start()]):
            continue
        names.append(word)
    return names


def _facts(phrase: str, *, names: bool) -> list[str]:
    """Dice expressions and numbers in the phrase, and with `names` its capitalised names, else
    its area labels (a name check covers them)."""
    phrase = normalise(phrase)
    rest = _DICE.sub(" ", phrase)
    words = _names(rest) if names else _LABEL.findall(rest)
    return _DICE.findall(phrase) + _NUMBER.findall(rest) + words


_UNITS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
)
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety"
_WORD_VALUES = {w: i for i, w in enumerate(_UNITS.split())} | {
    w: 20 + 10 * i for i, w in enumerate(_TENS.split())
}
_WORD = "|".join([*_WORD_VALUES, "hundred", "thousand"])
# words joined by hyphens or spaces; "and" only after a scale ("two hundred and fifty")
_JOIN = r"(?:-| |(?<=hundred) and |(?<=thousand) and )"
_NUMBER_WORDS = re.compile(rf"\b(?:{_WORD})(?:{_JOIN}(?:{_WORD}))*\b", re.I)


def word_number(words: str) -> int:
    """The value of a number written in words: "two hundred and fifty" is 250."""
    total = current = 0
    for word in re.split(r"[- ]+", words.lower().replace(" and ", " ")):
        if word == "hundred":
            current = (current or 1) * 100
        elif word == "thousand":
            total, current = total + (current or 1) * 1000, 0
        else:
            current += _WORD_VALUES[word]
    return total + current


def _number_words(normalised_text: str, answer: str) -> list[str]:
    """Numbers written in words in the answer whose value the text has in neither words nor
    digits. "one" alone is left out: it is mostly a pronoun ("the one who")."""
    missing = []
    for match in _NUMBER_WORDS.finditer(normalise(answer)):
        phrase, value = match.group(), word_number(match.group())
        forms = (phrase, str(value), f"{value:,}")
        if phrase.lower() != "one" and not any(contains(normalised_text, f) for f in forms):
            missing.append(phrase)
    return missing


def unsupported(text: str, answer: str) -> list[str]:
    """Numbers (in digits or words), dice expressions and names in the answer that the
    (normalised) text lacks."""
    facts = [f for f in _facts(answer, names=True) if not contains(text, f)]
    return facts + _number_words(text, answer)


def invented_numbers(text: str, question: str) -> list[str]:
    """Numbers, dice expressions and area labels in the question that the (normalised) text lacks.

    Other names are allowed: a question may name the asker's own character.
    """
    return [f for f in _facts(question, names=False) if not contains(text, f)]


def parse_pairs(reply: str) -> list | None:
    """The reply's list of pairs, or None when the reply is not the expected structure."""
    try:
        data = json.loads(reply)
    except ValueError:
        return None
    pairs = data.get("pairs") if isinstance(data, dict) else None
    return pairs if isinstance(pairs, list) else None


ELLIPSIS = re.compile(r"\.{3}")  # NFKC turns "…" into "..."
MIN_QUOTE_WORDS = 3  # a shorter quote ("Strength") is found in almost any document
MIN_PIECE_WORDS = 4  # a shortened quote proves something only if its pieces are this long


def quoted(normalised_text: str, quote: str) -> bool:
    """The quote is in the text, whole or as pieces left after "..." shortening."""
    quote = normalise(quote).strip("\"' ").rstrip(".!?;:,")
    if len(quote.split()) < MIN_QUOTE_WORDS:
        return False
    if contains(normalised_text, quote):
        return True
    pieces = [p.strip(" ,;:").rstrip(".!?") for p in ELLIPSIS.split(quote)]
    pieces = [p for p in pieces if p]
    return (
        len(pieces) > 1
        and all(len(p.split()) >= MIN_PIECE_WORDS for p in pieces)
        and all(contains(normalised_text, p) for p in pieces)
    )


def drop_counts(rejected: Rejected) -> Counter:
    return Counter(reason for reason, _ in rejected)


def check_reply(text: str, reply: str, title: str | None = None) -> tuple[list[dict], Rejected]:
    """The model's pairs that pass the check, and the dropped ones with their reason.

    With a `title` (an adventure's), every question must also contain it, case ignored.
    """
    pairs = parse_pairs(reply)
    if pairs is None:
        return [], [(BAD_REPLY, reply)]
    text = normalise(text)
    title = normalise(title).lower() if title else None
    kept: list[dict] = []
    rejected: Rejected = []
    seen: set[str] = set()
    for pair in pairs:
        fields = (
            [pair.get(k) for k in ("question", "answer", "quote")] if isinstance(pair, dict) else []
        )
        if len(fields) != 3 or not all(isinstance(f, str) for f in fields):
            rejected.append((BAD_REPLY, pair))
            continue
        question, answer, quote = (f.strip() for f in fields)
        key = normalise(question).lower()
        if not question or not answer:
            reason = EMPTY
        elif key in seen:
            reason = DUPLICATE_QUESTION
        elif title and title not in key:
            reason = MISSING_TITLE
        elif not quoted(text, quote):
            reason = MISSING_QUOTE
        elif invented_numbers(text, question):
            reason = INVENTED_NUMBER
        elif unsupported(text, answer):
            reason = UNSUPPORTED_FACT
        else:
            seen.add(key)
            kept.append({"question": question, "answer": answer, "quote": quote})
            continue
        rejected.append((reason, {"question": question, "answer": answer, "quote": quote}))
    return kept, rejected

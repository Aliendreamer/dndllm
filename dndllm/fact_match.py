"""Whether an answer states the expected facts: a port of DndMcpAICsharpFun's FactMatcher
(Features/Eval/Runner/FactMatcher.cs), so "passed" means the same in both projects.

A fact is a list of variants; an answer passes when every fact has a variant in it. Text is
normalised (lowercase; whitespace and , * _ ` : removed; Unicode dashes to -, curly quotes to ').
A variant starting `re:` is a regular expression on the normalised answer; any other variant is a
normalised substring whose numeric ends are not glued to other digits (so "d6" is not in "d60",
nor "2" in "1/2").

This is not `dndllm.qa.check.normalise`, which keeps spaces and matches whole words in book text:
keep the two apart, so "passed" stays the C# rule.
"""

import re
from functools import lru_cache

_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")
_DROP = set(" ,*_`:")
_DASHES = {chr(c): "-" for c in range(0x2010, 0x2016)} | {"−": "-"}
_FOLD = str.maketrans({**_DASHES, "‘": "'", "’": "'"})


def normalise(text: str) -> str:
    text = _ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), text)
    return "".join(c for c in text.translate(_FOLD) if not c.isspace() and c not in _DROP).lower()


def _digit(c: str) -> bool:
    return "0" <= c <= "9"


def _glued_left(h: str, i: int) -> bool:
    return i > 0 and (_digit(h[i - 1]) or (h[i - 1] == "/" and i > 1 and _digit(h[i - 2])))


def _glued_right(h: str, end: int) -> bool:
    return end < len(h) and (
        _digit(h[end]) or (h[end] == "/" and end + 1 < len(h) and _digit(h[end + 1]))
    )


def _contains_clean(h: str, v: str) -> bool:
    if not v:
        return False
    start = 0
    while (i := h.find(v, start)) >= 0:
        end = i + len(v)
        if not (_digit(v[0]) and _glued_left(h, i)) and not (
            _digit(v[-1]) and _glued_right(h, end)
        ):
            return True
        start = i + 1
    return False


_normal_variant = lru_cache(maxsize=65536)(normalise)  # variants repeat across questions


def _matches(h: str, variant: str) -> bool:
    if variant.startswith("re:"):
        return re.search(variant[3:], h) is not None
    return _contains_clean(h, _normal_variant(variant))


def any_match(fact: list[str], normalised: str) -> bool:
    """Whether one fact has a variant in an already normalised text."""
    return any(_matches(normalised, v) for v in fact)


def all_match(facts: list[list[str]], answer: str) -> bool:
    """True when every fact has at least one variant in the answer (no facts: True, as the
    original)."""
    h = normalise(answer)
    return all(any_match(fact, h) for fact in facts)

# cspell:ignore Varnhold
import hashlib
from collections import Counter

import pytest

from dndllm.qa.cache import reply_key
from dndllm.qa.client import request_options
from dndllm.qa.prompt import (
    ADVENTURE_PROMPT_VERSION,
    ADVENTURE_SHAPES,
    PROMPT_VERSION,
    SHAPES,
    pair_count,
    prompt_for,
    shapes_for,
    system_prompt,
)
from tests.qa_fixtures import cosmere_docs, fivetools_docs


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [(600, 4), (10, 1), (75, 1), (5000, 6), (150, 1), (225, 2), (900, 6), (1000, 6)],
)
def test_pairs_scale_with_length_within_the_limits(tokens, expected):
    assert pair_count(tokens, per=150, low=1, high=6) == expected


TEXT = "Header\n\nSome invented rules text."


def test_prompt_names_the_count_and_the_rules():
    prompt = system_prompt(4, TEXT)
    assert "exactly 4 pairs" in prompt
    assert "word for word" in prompt and '"quote"' in prompt
    assert "do not calculate" in prompt.lower()
    assert PROMPT_VERSION >= 4


def test_one_pair_is_singular():
    assert "exactly 1 pair " in system_prompt(1, TEXT)


def test_each_pair_gets_its_shape_in_order():
    shapes = shapes_for(TEXT, 5)
    prompt = system_prompt(5, TEXT)
    for i, shape in enumerate(shapes, 1):
        assert f"{i}. {SHAPES[shape][0]}" in prompt
    assert "6." not in prompt


@pytest.mark.parametrize("table", [SHAPES, ADVENTURE_SHAPES], ids=["player", "adventure"])
def test_shapes_are_stable_per_text_and_follow_the_target_shares(table):
    assert shapes_for(TEXT, 6, table) == shapes_for(TEXT, 6, table)
    drawn = Counter(s for n in range(3000) for s in shapes_for(f"document {n}", 2, table))
    total = sum(drawn.values())
    for name, (_, share) in table.items():
        assert abs(drawn[name] / total - share / 100) < 0.03, name
    assert sum(share for _, share in table.values()) == 100


def test_adventure_shares():
    shares = {name: share for name, (_, share) in ADVENTURE_SHAPES.items()}
    assert shares == {"plain": 40, "location": 20, "situation": 20, "running": 20}


# The player prompt and its cache key, pinned: stored replies must keep matching them.
def test_player_prompt_and_key_are_unchanged():
    prompt = system_prompt(5, TEXT)
    assert hashlib.sha256(prompt.encode()).hexdigest() == (
        "51091fb98a6144edcbfac027dca18693e49cf8eed476b7c71ef3b8fb7ccdb802"
    )
    key = reply_key(PROMPT_VERSION, "ministral-3-text:8b", request_options(1234), 5, TEXT)
    assert key == "703d8bcb3b0ad00f91ead303e61ab85d328df9ef9fcb36406ffead7aa0945d8d"


def _doc(doc_id):
    return next(d for d in fivetools_docs() + cosmere_docs() if d["id"] == doc_id)


def test_adventure_documents_get_the_adventure_prompt_with_the_exact_title():
    doc = _doc("vh.town")
    prompt = prompt_for(doc, 3)
    assert (prompt.version, prompt.title) == (ADVENTURE_PROMPT_VERSION, "Secrets of Varnhold")
    assert '"Secrets of Varnhold"' in prompt.system and "exactly 3 pairs" in prompt.system
    for i, shape in enumerate(shapes_for(doc["text"], 3, ADVENTURE_SHAPES), 1):
        assert f"{i}. {ADVENTURE_SHAPES[shape][0]}" in prompt.system
    assert "Dungeon Master" in prompt.system and "word for word" in prompt.system
    assert "K20" not in prompt.system  # an example label was copied into questions (pilot)
    assert "as the document writes them" in prompt.system
    assert "in digits or in words" in prompt.system  # a pilot answer added up "six" trunks


@pytest.mark.parametrize("doc_id", ["zen.intro", "alpha.rules"])
def test_other_documents_get_the_player_prompt(doc_id):
    doc = _doc(doc_id)
    prompt = prompt_for(doc, 2)
    assert (prompt.version, prompt.title) == (PROMPT_VERSION, None)
    assert prompt.system == system_prompt(2, doc["text"])


def test_the_two_prompts_never_share_a_cache_key():
    doc = _doc("vh.town")
    options = request_options(1)
    adventure = reply_key(prompt_for(doc, 2).version, "m", options, 2, doc["text"])
    player = reply_key(PROMPT_VERSION, "m", options, 2, doc["text"])
    assert adventure != player

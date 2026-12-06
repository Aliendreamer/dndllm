from collections import Counter

import pytest

from dndllm.qa.prompt import PROMPT_VERSION, SHAPES, pair_count, shapes_for, system_prompt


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


def test_shapes_are_stable_per_text_and_follow_the_target_shares():
    assert shapes_for(TEXT, 6) == shapes_for(TEXT, 6)
    drawn = Counter(s for n in range(3000) for s in shapes_for(f"document {n}", 2))
    total = sum(drawn.values())
    for name, (_, share) in SHAPES.items():
        assert abs(drawn[name] / total - share / 100) < 0.03, name
    assert sum(share for _, share in SHAPES.values()) == 100

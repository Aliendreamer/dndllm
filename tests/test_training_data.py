"""Which text each training step reads (spec: pretraining, Data mix)."""

import numpy as np
import pytest

from dndllm.config_util import ConfigError
from dndllm.training.config import load_config
from dndllm.training.data import BLOCK, Mix, Windows, block_counts, open_mix, val_windows
from tests.training_fixtures import CONTEXT, TRAIN_TOKENS, make_run


def numbered(n: int, first: int = 0) -> Windows:
    """`n` windows of 4 tokens whose first token tells the window apart."""
    return Windows([np.arange(first, first + 4 * n + 1)], 4)


def starts(mix: Mix, start: int, count: int) -> list[int]:
    return mix.windows(start, count)[:, 0].tolist()


def test_windows_cover_each_file_in_order_and_overlap_by_the_target_token():
    w = Windows([np.arange(10), np.arange(100, 104), np.arange(200, 209)], 4)
    assert len(w) == 4  # 2 + 0 (too short) + 2
    assert [w[i].tolist() for i in range(4)] == [
        [0, 1, 2, 3, 4],
        [4, 5, 6, 7, 8],
        [200, 201, 202, 203, 204],
        [204, 205, 206, 207, 208],
    ]


def test_block_counts_round_to_the_whole_block():
    assert block_counts([0.686, 0.196, 0.098, 0.02]) == [686, 196, 98, 20]
    assert sum(block_counts([1 / 3] * 3)) == BLOCK


def test_every_block_holds_the_exact_shares():
    mix = Mix([("a", 0.7, numbered(5000)), ("b", 0.3, numbered(50, first=100_000))], seed=1)
    for block in (0, 3):
        got = starts(mix, block * BLOCK, BLOCK)
        assert sum(s >= 100_000 for s in got) == 300


def test_each_window_is_read_once_per_pass_and_passes_differ():
    mix = Mix([("a", 1.0, numbered(700))], seed=1)
    first, second = starts(mix, 0, 700), starts(mix, 700, 700)
    assert sorted(first) == sorted(second) == [4 * i for i in range(700)]
    assert first != second != sorted(second)


def test_same_place_same_data_in_any_order_and_the_seed_matters():
    def mix(seed):
        return Mix([("a", 0.6, numbered(300)), ("b", 0.4, numbered(90, 9000))], seed)

    one = mix(1)
    late, early = starts(one, 2990, 25), starts(one, 0, 25)
    assert late == starts(mix(1), 2990, 25)
    assert early == starts(one, 0, 25) == starts(mix(1), 0, 10) + starts(mix(1), 10, 15)
    assert early != starts(mix(2), 0, 25)


def test_game_sources_are_one_stream_so_size_decides(tmp_path):
    mix = open_mix(load_config(make_run(tmp_path)))
    sizes = {s.name: len(s.windows) for s in mix.streams}
    game = sum((TRAIN_TOKENS[s] - 1) // CONTEXT for s in ("dnd", "dnd_5etools", "cosmere"))
    assert sizes["game"] == game and len(sizes) == 4
    assert {s.name: s.per_block for s in mix.streams} == {
        "fineweb_edu": 686,
        "cosmopedia": 196,
        "gutenberg": 98,
        "game": 20,
    }


@pytest.mark.parametrize("share, names", [(0, 3), (1, 1)])
def test_a_side_with_no_share_is_left_out(tmp_path, share, names):
    mix = open_mix(load_config(make_run(tmp_path, game_share=share)))
    assert len(mix.streams) == names


def test_too_small_a_share_or_source_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="game"):
        open_mix(load_config(make_run(tmp_path, game_share=0.0001)))
    with pytest.raises(ConfigError, match="gutenberg"):
        Mix([("gutenberg", 1.0, numbered(0))], seed=1)


def test_validation_windows_are_spread_over_the_held_out_text(tmp_path):
    cfg = load_config(make_run(tmp_path))
    val = val_windows(cfg)
    assert list(val) == ["fineweb_edu", "cosmopedia", "gutenberg", "dnd", "dnd_5etools", "cosmere"]
    assert all(v.shape == (4, CONTEXT + 1) for v in val.values())  # 4 of the 6 there are
    held_out = np.fromfile(tmp_path / "tokens/dnd/val-00000.bin", dtype="<u2")
    assert val["dnd"][0].tolist() == held_out[: CONTEXT + 1].tolist()
    assert val["dnd"][-1].tolist() == held_out[5 * CONTEXT : 6 * CONTEXT + 1].tolist()

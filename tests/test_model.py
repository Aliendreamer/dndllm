"""The model and its config (spec: language-model)."""

import pytest
import torch
import yaml

from dndllm.config_util import ConfigError
from dndllm.model.config import NORM_EPS, ROPE_THETA, load_config, parse_config
from dndllm.model.qwen3 import Qwen3, greedy, greedy_cached
from tests.model_fixtures import tiny_config

RAW = dict(vocab_size=300, context=32, layers=2, width=32, heads=4, ff_width=48)


def _model(**changes) -> Qwen3:
    torch.manual_seed(0)
    return Qwen3(tiny_config(**changes)).eval()


def _ids(n: int = 20) -> torch.Tensor:
    return torch.randint(0, 300, (2, n), generator=torch.Generator().manual_seed(1))


def test_proving_run_config_gives_about_124m_parameters():
    cfg = load_config("configs/model/small.yaml")
    with torch.device("meta"):
        model = Qwen3(cfg)
    assert 124e6 < sum(p.numel() for p in model.parameters()) < 125e6
    assert cfg.context == 2048 and cfg.vocab_size == 32768


def test_config_file_round_trip(tmp_path):
    path = tmp_path / "m.yaml"
    path.write_text(yaml.safe_dump(RAW))
    assert load_config(path) == tiny_config()


@pytest.mark.parametrize("field", sorted(RAW))
@pytest.mark.parametrize("bad", [0, -1, "x", True, 1.5, None])
def test_bad_numbers_name_the_field(field, bad):
    with pytest.raises(ConfigError, match=field):
        parse_config({**RAW, field: bad})


@pytest.mark.parametrize("heads", [5, 32])  # does not divide 32; leaves 1 (odd) per head
def test_width_must_split_evenly_over_the_heads(heads):
    with pytest.raises(ConfigError, match="width"):
        parse_config({**RAW, "heads": heads})


def test_unknown_field_and_wrong_shape_are_refused():
    with pytest.raises(ConfigError, match="depth"):
        parse_config({**RAW, "depth": 3})
    with pytest.raises(ConfigError, match="mapping"):
        parse_config([1])


def test_rotary_base_is_optional_and_defaults_to_the_old_value():
    assert parse_config(RAW).rope_theta == ROPE_THETA
    assert parse_config({**RAW, "rope_theta": 500000}).rope_theta == 500000.0


@pytest.mark.parametrize("bad", [1, 0.5, -3, "x", True, None])
def test_bad_rotary_base_names_the_field(bad):
    with pytest.raises(ConfigError, match="rope_theta"):
        parse_config({**RAW, "rope_theta": bad})


def test_rotary_base_turns_the_positions():
    with torch.no_grad():
        assert not torch.allclose(_model()(_ids()), _model(rope_theta=500000.0)(_ids()))


@pytest.mark.parametrize("theta", [ROPE_THETA, 500000.0])
def test_output_equals_the_reference_qwen3(theta):
    from transformers import Qwen3Config, Qwen3ForCausalLM

    cfg, model = tiny_config(rope_theta=theta), _model(rope_theta=theta)
    reference = Qwen3ForCausalLM(
        Qwen3Config(
            vocab_size=cfg.vocab_size,
            hidden_size=cfg.width,
            intermediate_size=cfg.ff_width,
            num_hidden_layers=cfg.layers,
            num_attention_heads=cfg.heads,
            num_key_value_heads=cfg.heads,
            head_dim=cfg.head_width,
            max_position_embeddings=cfg.context,
            rms_norm_eps=NORM_EPS,
            rope_parameters={"rope_type": "default", "rope_theta": theta},
            tie_word_embeddings=True,
        )
    ).eval()
    result = reference.load_state_dict(model.state_dict(), strict=False)
    # the shared output table is the only weight we don't store twice
    assert result.missing_keys in ([], ["lm_head.weight"]) and not result.unexpected_keys
    with torch.no_grad():
        ours, theirs = model(_ids()), reference(_ids()).logits
    assert ours.std() > 1e-3
    torch.testing.assert_close(ours, theirs, atol=1e-5, rtol=1e-4)


def test_later_tokens_do_not_change_earlier_outputs():
    model, ids = _model(), _ids()
    changed = ids.clone()
    changed[:, 12:] = (changed[:, 12:] + 7) % 300
    with torch.no_grad():
        a, b = model(ids), model(changed)
    torch.testing.assert_close(a[:, :12], b[:, :12])
    assert not torch.allclose(a[:, 12:], b[:, 12:])


def test_input_longer_than_the_context_is_refused():
    with pytest.raises(ValueError, match=r"33.*32"):
        _model()(_ids(33))


def test_first_loss_is_that_of_an_even_guess():
    model, ids = _model(), _ids(32)
    with torch.no_grad():
        loss = torch.nn.functional.cross_entropy(
            model(ids[:, :-1]).flatten(0, 1), ids[:, 1:].flatten()
        )
    assert abs(loss.item() - torch.log(torch.tensor(300.0)).item()) < 0.3


def test_greedy_extends_until_the_limit_or_the_stop_token():
    model = _model()
    out = greedy(model, [5, 6, 7], 4)
    assert len(out) == 4
    with torch.no_grad():
        assert out[0] == model(torch.tensor([[5, 6, 7]]))[0, -1].argmax().item()
    assert greedy(model, [5, 6, 7], 4, stop=out[0]) == []


@pytest.mark.parametrize("length", [1, 7, 20])
def test_cached_greedy_gives_the_same_tokens_as_reading_everything_again(length):
    torch.manual_seed(3)
    model = Qwen3(tiny_config()).eval()
    ids = torch.randint(0, 300, (length,)).tolist()
    slow = greedy(model, ids, 12)
    assert greedy_cached(model, ids, 12) == slow
    assert greedy_cached(model, ids, 12, {slow[3]}) == slow[: slow.index(slow[3])]


def test_cached_scores_match_the_full_read():
    torch.manual_seed(3)
    model = Qwen3(tiny_config()).eval()
    ids = torch.randint(0, 300, (1, 16))
    cache = model.new_cache()
    with torch.no_grad():
        parts = [model(ids[:, :9], cache), model(ids[:, 9:10], cache), model(ids[:, 10:11], cache)]
        full = model(ids[:, :11])
    torch.testing.assert_close(torch.cat(parts, dim=1), full, atol=1e-4, rtol=1e-4)


def test_cached_greedy_stops_at_the_end_of_the_context():
    model = Qwen3(tiny_config()).eval()
    assert len(greedy_cached(model, [5] * 30, 10)) == 3  # context 32: positions 30 and 31 are read

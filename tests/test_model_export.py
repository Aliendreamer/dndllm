"""Export to GGUF (spec: Export to Ollama)."""

import numpy as np
import pytest
import torch
from gguf import GGUFReader

from dndllm.model.config import NORM_EPS
from dndllm.model.export import ExportError, write_gguf
from dndllm.model.qwen3 import Qwen3
from tests.model_fixtures import tiny_config, tiny_tokenizer


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    folder = tmp_path_factory.mktemp("export")
    tok = tiny_tokenizer(folder)
    torch.manual_seed(0)
    model = Qwen3(tiny_config(context=64, rope_theta=500000.0))
    path = folder / "m.gguf"
    write_gguf(model, folder, path)
    return model, tok, GGUFReader(path)


def _value(reader, key):
    return reader.fields[key].contents()


def test_every_weight_is_in_the_file(exported):
    model, _, reader = exported
    tensors = {t.name: t for t in reader.tensors}
    assert len(tensors) == len(model.state_dict())
    embed = model.state_dict()["model.embed_tokens.weight"].numpy()
    np.testing.assert_allclose(tensors["token_embd.weight"].data, embed, atol=1e-4)
    for layer in (0, 1):
        for ours, theirs in {
            "self_attn.q_proj": "attn_q",
            "self_attn.k_proj": "attn_k",
            "self_attn.v_proj": "attn_v",
            "self_attn.o_proj": "attn_output",
            "self_attn.q_norm": "attn_q_norm",
            "self_attn.k_norm": "attn_k_norm",
            "mlp.gate_proj": "ffn_gate",
            "mlp.up_proj": "ffn_up",
            "mlp.down_proj": "ffn_down",
            "input_layernorm": "attn_norm",
            "post_attention_layernorm": "ffn_norm",
        }.items():
            want = model.state_dict()[f"model.layers.{layer}.{ours}.weight"].numpy()
            got = tensors[f"blk.{layer}.{theirs}.weight"].data
            np.testing.assert_allclose(got, want, atol=1e-4, err_msg=ours)
    assert "output_norm.weight" in tensors


def test_layout_settings(exported):
    model, _, reader = exported
    cfg = model.cfg
    assert _value(reader, "general.architecture") == "qwen3"
    for key, want in {
        "block_count": cfg.layers,
        "context_length": cfg.context,
        "embedding_length": cfg.width,
        "feed_forward_length": cfg.ff_width,
        "attention.head_count": cfg.heads,
        "attention.head_count_kv": cfg.heads,
        "attention.key_length": cfg.head_width,
        "attention.value_length": cfg.head_width,
        "attention.layer_norm_rms_epsilon": pytest.approx(NORM_EPS),
        "rope.freq_base": pytest.approx(500000.0),
    }.items():
        assert _value(reader, f"qwen3.{key}") == want, key


def test_tokenizer_is_in_the_file(exported):
    _, tok, reader = exported
    tokens = _value(reader, "tokenizer.ggml.tokens")
    assert tokens == [tok.id_to_token(i) for i in range(tok.get_vocab_size())]
    assert _value(reader, "tokenizer.ggml.model") == "gpt2"
    assert _value(reader, "tokenizer.ggml.pre") == "qwen2"
    merges = _value(reader, "tokenizer.ggml.merges")
    assert len(merges) == 300 - 256 - 3 and all(len(m.split(" ")) == 2 for m in merges)
    types = _value(reader, "tokenizer.ggml.token_type")
    assert types[:3] == [3, 3, 3] and set(types[3:]) == {1}
    assert _value(reader, "tokenizer.ggml.eos_token_id") == 0
    assert _value(reader, "tokenizer.ggml.add_bos_token") is False


def test_vocabulary_mismatch_is_refused(tmp_path):
    tiny_tokenizer(tmp_path)
    with pytest.raises(ExportError, match=r"301.*300"):
        write_gguf(Qwen3(tiny_config(vocab_size=301)), tmp_path, tmp_path / "m.gguf")
    assert not (tmp_path / "m.gguf").exists()


def test_a_weight_the_format_does_not_know_is_refused(tmp_path):
    tiny_tokenizer(tmp_path)
    model = Qwen3(tiny_config())
    model.extra = torch.nn.Parameter(torch.zeros(2, 2))
    with pytest.raises(ExportError, match="extra"):
        write_gguf(model, tmp_path, tmp_path / "m.gguf")

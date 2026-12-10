"""A model and our tokenizer → one GGUF file, the format Ollama reads (design D3)."""

from __future__ import annotations

import json
from pathlib import Path

import gguf
import numpy as np
from tokenizers import Tokenizer

from dndllm.io import write_atomic
from dndllm.model.config import NORM_EPS, ROPE_THETA
from dndllm.model.qwen3 import Qwen3
from dndllm.tokenizer.config import SPECIAL_TOKENS
from dndllm.tokenizer.train import TOKENIZER_FILE, load_tokenizer

ARCH = gguf.MODEL_ARCH.QWEN3


class ExportError(RuntimeError):
    """The model cannot be exported; the message says why."""


def read_tokenizer(folder: Path) -> Tokenizer:
    try:
        return load_tokenizer(folder)
    except Exception as exc:  # noqa: BLE001 - the tokenizers library raises plain Exception
        raise ExportError(
            f"cannot read {folder / TOKENIZER_FILE}; if this checkout is encrypted, unlock it "
            "with `git-crypt unlock <key file>`"
        ) from exc


def _add_layout(writer: gguf.GGUFWriter, model: Qwen3) -> None:
    cfg = model.cfg
    writer.add_vocab_size(cfg.vocab_size)
    writer.add_context_length(cfg.context)
    writer.add_block_count(cfg.layers)
    writer.add_embedding_length(cfg.width)
    writer.add_feed_forward_length(cfg.ff_width)
    writer.add_head_count(cfg.heads)
    writer.add_head_count_kv(cfg.heads)
    writer.add_key_length(cfg.head_width)
    writer.add_value_length(cfg.head_width)
    writer.add_layer_norm_rms_eps(NORM_EPS)
    writer.add_rope_freq_base(ROPE_THETA)
    writer.add_file_type(gguf.LlamaFileType.MOSTLY_F16)


def _add_tokenizer(writer: gguf.GGUFWriter, folder: Path, vocab_size: int) -> None:
    tok = read_tokenizer(folder)
    if tok.get_vocab_size() != vocab_size:
        raise ExportError(
            f"the model has {vocab_size} tokens but {folder} has {tok.get_vocab_size()}"
        )
    special = len(SPECIAL_TOKENS)  # the first ids
    kinds = [gguf.TokenType.CONTROL] * special + [gguf.TokenType.NORMAL] * (vocab_size - special)
    merges = json.loads((folder / TOKENIZER_FILE).read_text(encoding="utf-8"))["model"]["merges"]
    writer.add_tokenizer_model("gpt2")  # byte-level BPE
    writer.add_tokenizer_pre("qwen2")  # our split rule is Qwen2's
    writer.add_token_list([tok.id_to_token(i) for i in range(vocab_size)])
    writer.add_token_types(kinds)
    writer.add_token_merges([" ".join(pair) for pair in merges])
    writer.add_eos_token_id(tok.token_to_id(SPECIAL_TOKENS[0]))
    writer.add_add_bos_token(False)


def _add_weights(writer: gguf.GGUFWriter, model: Qwen3) -> None:
    names = gguf.get_tensor_name_map(ARCH, model.cfg.layers)
    for name, weight in model.state_dict().items():
        gguf_name = names.get_name(name, try_suffixes=(".weight",))
        if gguf_name is None:
            raise ExportError(f"the GGUF format has no place for the weight {name}")
        dtype = np.float16 if weight.dim() == 2 else np.float32  # norms stay exact
        data = weight.float().cpu().numpy().astype(dtype)
        writer.add_tensor(gguf_name, data)


def write_gguf(model: Qwen3, tokenizer_dir: Path, path: Path) -> None:
    """Write the model and tokenizer to `path`, with 16-bit weights."""

    def write(tmp: Path) -> None:
        writer = gguf.GGUFWriter(tmp, gguf.MODEL_ARCH_NAMES[ARCH])
        _add_layout(writer, model)
        _add_tokenizer(writer, tokenizer_dir, model.cfg.vocab_size)
        _add_weights(writer, model)
        writer.write_header_to_file()
        writer.write_kv_data_to_file()
        writer.write_tensors_to_file()
        writer.close()

    write_atomic(path, write)

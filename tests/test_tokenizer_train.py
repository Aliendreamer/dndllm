"""Tokenizer pipeline, training and atomic saving (spec: tokenizer)."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest
from tokenizers import Tokenizer

from dndllm.tokenizer import train as train_mod
from dndllm.tokenizer.config import SPECIAL_TOKENS
from dndllm.tokenizer.train import (
    TokenizerInUseError,
    load_tokenizer,
    train_tokenizer,
)
from tests.tokenizer_fixtures import cfg_fixture, make_config, make_data_tree  # noqa: F401  (cfg_fixture provides the `cfg` fixture)


@pytest.fixture(scope="module")
def trained(tmp_path_factory) -> tuple[Path, dict]:
    root = make_data_tree(tmp_path_factory.mktemp("data"))
    cfg = make_config(root)
    meta = train_tokenizer(cfg)
    return cfg.tokenizer_dir, meta


@pytest.fixture(scope="module")
def tok(trained) -> Tokenizer:
    return load_tokenizer(trained[0])


def test_digits_are_single_tokens(tok: Tokenizer) -> None:
    pieces = [tok.decode([i]) for i in tok.encode("Roll 1d8+15, DC 15").ids]
    digit_pieces = [p for p in pieces if any(c.isdigit() for c in p)]
    assert digit_pieces, pieces
    assert all(len(p.strip()) == 1 for p in digit_pieces), pieces


@pytest.mark.parametrize(
    "text",
    ["Café naïve 🐉 dragon", "é combining accent", "tab\tbell\x07 nul\x00 end", "日本語 Ελληνικά"],
)
def test_any_text_round_trips_to_nfc(tok: Tokenizer, text: str) -> None:
    enc = tok.encode(text)
    assert tok.decode(enc.ids) == unicodedata.normalize("NFC", text)
    assert None not in enc.ids
    assert tok.get_vocab_size() == len(tok.get_vocab())  # no unknown-token entry needed


def test_reserved_markers_are_single_tokens(tok: Tokenizer) -> None:
    for i, marker in enumerate(SPECIAL_TOKENS):
        assert tok.token_to_id(marker) == i
    ids = tok.encode("<|im_start|>user\nHi<|im_end|>").ids
    assert ids[0] == 1 and ids[-1] == 2
    assert ids.count(1) == 1 and ids.count(2) == 1


def test_vocab_size_matches_config(tok: Tokenizer) -> None:
    assert tok.get_vocab_size() == 300


def test_output_files_and_metadata(trained) -> None:
    out, meta = trained
    names = {p.name for p in out.iterdir()}
    assert {
        "tokenizer.json",
        "tokenizer_config.json",
        "special_tokens_map.json",
        "meta.json",
    } <= names
    saved = json.loads((out / "meta.json").read_text())
    assert saved == meta
    assert len(meta["fingerprint"]) == 64
    assert meta["vocab_size"] == 300 and meta["domain_weight"] == 0.1 and meta["seed"] == 7
    assert set(meta["sample_chars"]) == {"fineweb_edu", "cosmopedia", "gutenberg", "dnd", "cosmere"}
    config = json.loads((out / "tokenizer_config.json").read_text())
    assert config["eos_token"] == "<|endoftext|>" and config["add_bos_token"] is False
    special = json.loads((out / "special_tokens_map.json").read_text())
    assert special["additional_special_tokens"] == ["<|im_start|>", "<|im_end|>"]


def test_same_config_same_tokenizer(tmp_path: Path) -> None:
    root = make_data_tree(tmp_path)
    a = train_tokenizer(make_config(root, tokenizer_dir=str(tmp_path / "a")))
    b = train_tokenizer(make_config(root, tokenizer_dir=str(tmp_path / "b")))
    assert (tmp_path / "a" / "tokenizer.json").read_bytes() == (
        tmp_path / "b" / "tokenizer.json"
    ).read_bytes()
    assert a["fingerprint"] == b["fingerprint"]


def test_interrupted_training_leaves_no_tokenizer(cfg, monkeypatch) -> None:

    def broken_sample(cfg, weight=None):
        yield "fineweb_edu", "some text"
        raise KeyboardInterrupt

    monkeypatch.setattr(train_mod, "iter_sample", broken_sample)
    with pytest.raises(KeyboardInterrupt):
        train_tokenizer(cfg)
    assert not cfg.tokenizer_dir.exists()
    assert not list(cfg.tokenizer_dir.parent.glob("tokenizer*"))


def test_interrupted_retrain_keeps_old_tokenizer(cfg, monkeypatch) -> None:
    meta = train_tokenizer(cfg)

    def broken_sample(cfg, weight=None):
        raise RuntimeError("disk on fire")
        yield  # pragma: no cover

    monkeypatch.setattr(train_mod, "iter_sample", broken_sample)
    with pytest.raises(RuntimeError):
        train_tokenizer(cfg)
    assert json.loads((cfg.tokenizer_dir / "meta.json").read_text()) == meta


def test_retrain_over_tokenizer_in_use_needs_force(cfg) -> None:
    meta = train_tokenizer(cfg)
    index = cfg.tokens_dir / "dnd" / "index.json"
    index.parent.mkdir(parents=True)
    index.write_text(json.dumps({"tokenizer_fingerprint": meta["fingerprint"], "files": []}))
    with pytest.raises(TokenizerInUseError, match="dnd"):
        train_tokenizer(cfg)
    assert train_tokenizer(cfg, force=True)["fingerprint"] == meta["fingerprint"]


def test_literal_markers_in_sample_are_plain_text(tok: Tokenizer) -> None:
    # The saved tokenizer keeps real markers for chat use; training and token files opt out.
    assert tok.encode("<|im_end|>").ids == [2]


def test_crash_between_folder_renames_restores_old_tokenizer(cfg, monkeypatch) -> None:
    meta = train_tokenizer(cfg)
    old = cfg.tokenizer_dir.with_name(cfg.tokenizer_dir.name + ".old")
    cfg.tokenizer_dir.rename(old)  # as if the run crashed after moving the old one aside

    def broken_sample(cfg, weight=None):
        raise RuntimeError("crash again")
        yield  # pragma: no cover

    monkeypatch.setattr(train_mod, "iter_sample", broken_sample)
    with pytest.raises(RuntimeError):
        train_tokenizer(cfg)
    assert json.loads((cfg.tokenizer_dir / "meta.json").read_text()) == meta
    assert not old.exists()

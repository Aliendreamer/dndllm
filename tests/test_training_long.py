"""Checks of a long-context run (spec: long-context). The tiny model stands in for the 8k one:
the old length and the passage lengths are scaled down."""

from __future__ import annotations

import numpy as np
import pytest
import torch
import yaml

from dndllm.io import write_json
from dndllm.tokenizer.config import SPECIAL_TOKENS
from dndllm.tokenizer.train import fingerprint, load_tokenizer
from dndllm.training import long
from dndllm.training.config import TrainingError, load_config
from dndllm.training.data import val_windows
from dndllm.training.loop import Trainer
from tests.test_training_run import rows, run
from tests.training_fixtures import TRAIN_TOKENS, make_run, write_tokens

LONG = 256  # the tiny long context: room for the needle and request in bytes


@pytest.fixture(autouse=True)
def scaled(monkeypatch):
    monkeypatch.setattr(long, "SHORT", 16)
    monkeypatch.setattr(long, "LENGTHS", (150, 200, 248, 300))  # 300 cannot fit in 256


def _long_run(tmp_path, **changes):
    path = make_run(tmp_path, **changes)
    model = tmp_path / "model.yaml"
    model.write_text(yaml.safe_dump({**yaml.safe_load(model.read_text()), "context": LONG}))
    # enough text for windows of LONG tokens; the books have no document ends
    fp = fingerprint(tmp_path / "tokenizer" / "tokenizer.json")
    rng = np.random.default_rng(3)
    for source in TRAIN_TOKENS:
        low = len(SPECIAL_TOKENS) if source == "gutenberg" else 0
        files = [
            write_tokens(tmp_path / "tokens", source, split, rng.integers(low, 250, n))
            for split, n in (("train", 3 * LONG), ("val", 3 * LONG))
        ]
        write_json(
            tmp_path / "tokens" / source / "index.json",
            {"tokenizer_fingerprint": fp, "files": files},
        )
    raw = yaml.safe_load(path.read_text())
    raw["total_tokens"] = 3 * 4 * LONG  # 3 steps
    path.write_text(yaml.safe_dump(raw, sort_keys=False))
    return path


def _checks(path):
    cfg = load_config(path)
    return cfg, long.LongChecks(cfg, load_tokenizer(cfg.tokenizer_dir))


def test_quarters_average_to_the_english_score(tmp_path):
    cfg, checks = _checks(_long_run(tmp_path))
    trainer = Trainer(cfg, "cpu", use_compile=False)
    val = val_windows(cfg)
    scores = checks.run(trainer, {s: trainer.position_losses(val[s]) for s in cfg.general})
    english = cfg.english({s: trainer.score(val[s]) for s in cfg.general})
    quarters = [scores[f"english_q{i}"] for i in range(1, 5)]
    assert np.mean(quarters) == pytest.approx(english, rel=1e-5)


def test_scores_at_the_old_length_for_every_source(tmp_path):
    cfg, checks = _checks(_long_run(tmp_path))
    scores = checks.run(Trainer(cfg, "cpu", use_compile=False), {})
    for source in cfg.sources:
        assert scores[f"{source}_2k"] > 0
    assert checks.short_val["dnd"].shape[1] == long.SHORT + 1
    assert scores["english_2k"] == pytest.approx(
        sum(share * scores[f"{s}_2k"] for s, share in cfg.general.items())
    )


def test_find_the_number_passages(tmp_path):
    cfg, checks = _checks(_long_run(tmp_path))
    tok = load_tokenizer(cfg.tokenizer_dir)
    eot = tok.token_to_id(SPECIAL_TOKENS[0])
    cells = {(p.length, p.depth) for p in checks.passages}
    assert cells == {(n, d) for n in (150, 200, 248) for d in long.DEPTHS}  # 300 does not fit
    for p in checks.passages:
        assert len(p.ids) + long.ANSWER_TOKENS <= LONG
        assert eot not in p.ids
        assert len(str(p.number)) == 5
        assert tok.decode(p.ids).count(str(p.number)) == 1  # only in the needle
    again = long.LongChecks(cfg, tok).passages
    assert [(p.ids, p.number) for p in again] == [(p.ids, p.number) for p in checks.passages]


def test_a_model_that_copies_the_number_passes(tmp_path, monkeypatch):
    cfg, checks = _checks(_long_run(tmp_path))
    tok = load_tokenizer(cfg.tokenizer_dir)
    numbers = iter(p.number for p in checks.passages)
    monkeypatch.setattr(
        long, "greedy", lambda model, ids, limit, stop: tok.encode(f" {next(numbers)}.").ids
    )
    scores = checks.run(Trainer(cfg, "cpu", use_compile=False), {})
    assert scores["passkey"] == 1.0
    assert scores["passkey_150_50"] == 1.0


def test_no_long_english_is_refused(tmp_path):
    path = _long_run(tmp_path, general=dict(fineweb_edu=0.8, cosmopedia=0.2))
    with pytest.raises(TrainingError, match="gutenberg"):
        _checks(path)


def test_a_long_run_logs_and_shows_the_checks(tmp_path):
    from dndllm.training.loop import train

    path = _long_run(tmp_path)
    said: list[str] = []
    train(load_config(path), device="cpu", say=said.append)
    found = rows(path, "long")
    assert [r["step"] for r in found] == [r["step"] for r in rows(path, "val")]
    assert {"english_q1", "english_2k", "passkey", "dnd_2k"} <= set(found[0]["scores"])
    assert found[0]["windows"]["cosmere"] >= 1
    assert any("English by quarter" in line for line in said)
    assert any("find the number" in line for line in said)


def test_a_short_run_logs_no_checks(tmp_path):
    path = make_run(tmp_path)
    run(path)
    assert not rows(path, "long")


def test_position_losses_match_the_score(tmp_path):
    cfg, checks = _checks(_long_run(tmp_path))
    trainer = Trainer(cfg, "cpu", use_compile=False)
    windows = val_windows(cfg)["fineweb_edu"]
    by_position = trainer.position_losses(windows)
    assert by_position.shape == (LONG,)
    assert float(by_position.mean()) == pytest.approx(trainer.score(windows), rel=1e-5)
    assert torch.is_tensor(by_position)


def test_a_longer_number_does_not_pass(tmp_path, monkeypatch):
    cfg, checks = _checks(_long_run(tmp_path))
    tok = load_tokenizer(cfg.tokenizer_dir)
    numbers = iter(p.number for p in checks.passages)
    monkeypatch.setattr(
        long, "greedy", lambda model, ids, limit, stop: tok.encode(f" {next(numbers)}7").ids
    )
    assert checks.run(Trainer(cfg, "cpu", use_compile=False), {})["passkey"] == 0.0

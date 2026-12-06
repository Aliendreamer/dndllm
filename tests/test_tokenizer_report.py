"""Domain-weight comparison report (spec: tokenizer, design D6)."""

from __future__ import annotations

import json

from dndllm.tokenizer.report import compare_weights, format_report
from dndllm.tokenizer.train import train_tokenizer
from tests.tokenizer_fixtures import cfg_fixture  # noqa: F401  (cfg_fixture provides the `cfg` fixture)

VAL_SETS = {"fineweb_edu", "cosmopedia", "gutenberg", "dnd", "cosmere"}


def test_report_rows_per_weight_and_set_and_term(cfg) -> None:
    saved = train_tokenizer(cfg)["fingerprint"]

    report = compare_weights(cfg, weights=(0.0, 0.1))

    assert {(r["weight"], r["source"]) for r in report["validation"]} == {
        (w, s) for w in (0.0, 0.1) for s in VAL_SETS
    }
    for row in report["validation"]:
        assert row["tokens_per_word"] > 0 and row["chars_per_token"] > 0
    assert {(r["weight"], r["term"]) for r in report["terms"]} == {
        (w, t) for w in (0.0, 0.1) for t in ("Roshar", "1d8+5")
    }
    for row in report["terms"]:
        assert "".join(row["pieces"]) == " " + row["term"]
    # The saved tokenizer is untouched.
    assert json.loads((cfg.tokenizer_dir / "meta.json").read_text())["fingerprint"] == saved

    text = format_report(report)
    assert "tokens/word" in text and "Roshar" in text and "dnd" in text


def test_domain_weight_helps_domain_text(cfg) -> None:
    report = compare_weights(cfg, weights=(0.0, 0.25))
    per = {(r["weight"], r["source"]): r["tokens_per_word"] for r in report["validation"]}
    assert per[(0.25, "dnd")] < per[(0.0, "dnd")]


def test_sample_chars_override(cfg) -> None:
    report = compare_weights(cfg, weights=(0.1,), sample_chars=5_000)
    assert report["sample_chars"] == 5_000

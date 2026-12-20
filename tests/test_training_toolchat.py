"""Training on tool conversations, and the held-out check (specs instruction-tuning, tool-chat)."""

import json

import numpy as np
import pytest
import torch
import yaml

from dndllm.config_util import ConfigError
from dndllm.tokenizer.train import load_tokenizer
from dndllm.toolchat.check import check, run_check
from dndllm.training import loop
from dndllm.training.config import TrainingError, load_config
from dndllm.training.data import open_mix
from dndllm.training.loop import Trainer, identity, train
from dndllm.training.pairs import ID_BITS, NOT_COUNTED, open_pairs
from dndllm.training.toolchat import open_toolchat
from dndllm.training.tracking import _numbers
from tests.toolchat_fixtures import make_toolchat_run, write_conversations
from tests.training_fixtures import make_pairs_run, make_run

# --- config ---


def test_the_settings_load(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path))
    assert cfg.toolchat.name == "conversations.parquet" and cfg.toolchat_share == 0.5
    assert cfg.masked


@pytest.mark.parametrize("share", [0, -0.1, 1.1, "half", None])
def test_a_bad_share_is_refused(tmp_path, share):
    with pytest.raises(ConfigError, match="toolchat_share"):
        load_config(make_toolchat_run(tmp_path, toolchat_share=share))


def test_shares_above_1_are_refused_naming_both(tmp_path):
    with pytest.raises(ConfigError, match="pairs_share.*toolchat_share"):
        load_config(make_toolchat_run(tmp_path, pairs=True, toolchat_share=0.8))


def test_a_share_without_a_file_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="toolchat"):
        load_config(make_run(tmp_path, toolchat_share=0.5))


def test_a_missing_file_is_refused_before_training(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path, toolchat=str(tmp_path / "no.parquet")))
    with pytest.raises(TrainingError, match="no.parquet"):
        train(cfg, device="cpu", say=lambda line: None)


def test_a_file_without_held_out_conversations_is_refused(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path))
    write_conversations(cfg.toolchat, held=0)
    with pytest.raises(TrainingError, match="held-out"):
        train(cfg, device="cpu", say=lambda line: None)


# --- identity ---


def test_runs_without_tool_conversations_keep_their_identity(tmp_path):
    for path in (make_run(tmp_path / "a"), make_pairs_run(tmp_path / "b")):
        assert not [key for key in identity(load_config(path)) if "toolchat" in key]


def test_another_conversations_file_is_another_run(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path))
    before = identity(cfg)
    write_conversations(cfg.toolchat, count=13)
    after = identity(cfg)
    assert [k for k in before if before[k] != after[k]] == ["toolchat file"]


# --- windows ---


def test_the_windows_are_split_by_the_shares(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path, pairs=True))
    tok = load_tokenizer(cfg.tokenizer_dir)
    chats = open_toolchat(cfg, tok, None)
    mix = open_mix(cfg, open_pairs(cfg, tok).train.windows, chats.train.windows)
    blocks = {s.name: s.per_block for s in mix.streams}
    assert blocks["toolchat"] == 500 and blocks["pairs"] == 300
    assert sum(blocks.values()) == 1000


def test_only_assistant_turns_count_and_held_out_ones_are_not_trained_on(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path))
    tok = load_tokenizer(cfg.tokenizer_dir)
    chats = open_toolchat(cfg, tok, None)
    assert chats.train_count == 9 and [r["id"] for r in chats.held_rows] == ["c0", "c1", "c2"]
    windows = chats.train.windows
    everything = tok.decode((windows & ID_BITS).flatten().tolist(), skip_special_tokens=False)
    assert "the gold 5?" in everything and "the gold 1?" not in everything
    counted = windows[(windows & NOT_COUNTED) == 0]
    learned = tok.decode(counted.tolist(), skip_special_tokens=False)
    assert "the gate 5.<|im_end|>" in learned and "<tool_call>" in learned
    assert "AC 13" not in learned and "the gold" not in learned and "Persona" not in learned


def test_a_tool_result_does_not_change_the_loss(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path))
    tok = load_tokenizer(cfg.tokenizer_dir)
    window = open_toolchat(cfg, tok, None).train.windows[:1]
    trainer = Trainer(cfg, "cpu", use_compile=False)
    logits = torch.randn(1, window.shape[1] - 1, cfg.model.vocab_size)
    x, y = next(trainer._batches(window))
    other = torch.where((y == loop.IGNORE)[..., None], torch.randn_like(logits), logits)
    torch.testing.assert_close(loop.window_losses(logits, y), loop.window_losses(other, y))


def test_different_hold_outs_are_refused(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path, pairs=True))
    # the conversations' documents (t0, t1, …) are not those the pairs hold out
    with pytest.raises(TrainingError, match="hold out different documents"):
        train(cfg, device="cpu", say=lambda line: None)


# --- a run ---


def test_a_run_trains_scores_checks_and_repeats(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path, eval_steps=2))
    lines = []
    assert train(cfg, device="cpu", say=lines.append)["finished"]
    rows = [json.loads(ln) for ln in (cfg.run_dir / "metrics.jsonl").open()]
    assert all("toolchat" in r["losses"] for r in rows if r["kind"] == "val")
    checks = [r for r in rows if r["kind"] == "toolchat"]
    assert [r["step"] for r in checks] == [0, 2, 4]
    assert set(checks[0]["scores"]) == {
        "tool_call", "same_tool", "right_tool", "answer", "app_rule",
    }
    text = "\n".join(lines)
    assert "tool conversations: 9 to train on" in text
    assert "held-out tool conversations" in text and "tool call 0%" in text
    again = load_config(make_toolchat_run(tmp_path / "again", eval_steps=2))
    train(again, device="cpu", say=lambda line: None)
    losses = [
        [r["loss"] for r in map(json.loads, (c.run_dir / "metrics.jsonl").open())
         if r["kind"] == "train"]
        for c in (cfg, again)
    ]
    assert losses[0] == losses[1]


def test_a_validation_asks_only_some_of_the_held_out_conversations(tmp_path, monkeypatch):
    monkeypatch.setattr(loop, "AT_VALIDATION", 2)
    cfg = load_config(make_toolchat_run(tmp_path))
    train(cfg, device="cpu", say=lambda line: None, stop_at=1)
    rows = [json.loads(ln) for ln in (cfg.run_dir / "metrics.jsonl").open()]
    assert [len(r["conversations"]) for r in rows if r["kind"] == "toolchat"] == [2]


def test_the_checks_go_to_mlflow_under_their_own_names():
    row = {"kind": "toolchat", "step": 5, "scores": {"tool_call": 0.5, "answer": 0.25}}
    assert _numbers(row) == {"toolchat/tool_call": 0.5, "toolchat/answer": 0.25}


# --- the check ---

CALL = '<tool_call>\n{"name": "get_entity", "arguments": {"id": "x"}}\n</tool_call>'


def _check(tmp_path, says):
    cfg = load_config(make_toolchat_run(tmp_path))
    tok = load_tokenizer(cfg.tokenizer_dir)
    prompts = []

    def say(ids, limit):
        prompts.append(tok.decode(ids, skip_special_tokens=False))
        return next(said)

    said = iter(says)
    rows = open_toolchat(cfg, tok, None).held_rows
    return check(say, tok, rows), prompts


def test_the_check_scores_calls_tools_and_answers(tmp_path):
    result, prompts = _check(
        tmp_path,
        [
            CALL, "It is the gate 0.",
            CALL.replace("get_entity", "search_dnd"), "the gate 11.",
            CALL.replace("}}", "}"), "the gate 2",
        ],
    )  # fmt: skip
    assert result.scores == {
        "tool_call": pytest.approx(2 / 3),  # the third one's JSON is broken
        "same_tool": pytest.approx(1 / 3),
        "right_tool": pytest.approx(2 / 3),  # a fact may be searched for as well
        "answer": pytest.approx(2 / 3),
        "app_rule": pytest.approx(2 / 3),
    }
    ask, answer = prompts[:2]
    assert ask.endswith("the gold 0?<|im_end|>\n<|im_start|>assistant\n")
    assert answer.endswith("AC 13\n</tool_response><|im_end|>\n<|im_start|>assistant\n")
    assert "the gate 0" not in answer
    first = result.rows[0]
    assert first["expected_tool"] == "get_entity" and first["called"] == CALL
    assert first["answer"] == "It is the gate 0." and first["passed"] is True


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    path = make_toolchat_run(tmp_path_factory.mktemp("run"))
    cfg = load_config(path)
    train(cfg, device="cpu", say=lambda line: None)
    return path, next((cfg.run_dir / "checkpoints").glob("*.pt"))


def test_a_checkpoint_is_checked_on_its_own(trained):
    path, checkpoint = trained
    lines = []
    report = run_check(checkpoint, path, device="cpu", say=lines.append)
    saved = checkpoint.parent.parent / "toolchat" / f"{checkpoint.stem}.json"
    assert json.loads(saved.read_text()) == report
    assert len(report["conversations"]) == 3 and set(report["scores"]) >= {"tool_call", "answer"}
    assert any("tool call" in line for line in lines)


def test_a_checkpoint_of_a_run_without_conversations_is_refused(tmp_path, trained):
    _, checkpoint = trained
    raw = yaml.safe_load(trained[0].read_text())
    del raw["toolchat"], raw["toolchat_share"]
    other = tmp_path / "other.yaml"
    other.write_text(yaml.safe_dump(raw))
    with pytest.raises(TrainingError, match="toolchat"):
        run_check(checkpoint, other, device="cpu", say=lambda line: None)


def test_the_scores_reach_mlflow(trained, monkeypatch):
    from tests.test_training_tracking import FakeMlflow

    path, checkpoint = trained
    raw = yaml.safe_load(path.read_text())
    raw |= {"mlflow_tracking_uri": "http://mlflow.test", "mlflow_experiment": "dndllm"}
    path.write_text(yaml.safe_dump(raw))
    fake = FakeMlflow()
    monkeypatch.setattr("dndllm.training.tracking.connect", lambda uri: fake)
    lines = []
    report = run_check(checkpoint, path, device="cpu", say=lines.append)
    assert any("MLflow: run" in line for line in lines), lines
    assert report["scores"]


def test_windows_are_whole_numbers(tmp_path):
    cfg = load_config(make_toolchat_run(tmp_path))
    chats = open_toolchat(cfg, load_tokenizer(cfg.tokenizer_dir), None)
    assert chats.train.windows.dtype == np.int32


def test_questions_of_no_document_do_not_clash_with_the_pairs_hold_out():
    """Rules, crafting, lists and made-up names belong to no document the pairs hold out."""
    from dndllm.training.toolchat import check_holdout

    rows = {"train": [{"doc_id": ""}, {"doc_id": "a"}], "val": [{"doc_id": ""}, {"doc_id": "b"}]}
    check_holdout(rows, {"b"})


def test_the_sample_at_a_validation_has_every_kind():
    from dndllm.toolchat.check import sample

    kinds = [*["facts"] * 20, "rules", "crafting", "crafting"]
    rows = [{"id": str(i), "kind": kind} for i, kind in enumerate(kinds)]
    assert [r["id"] for r in sample(rows, 6)] == ["0", "20", "21", "1", "22", "2"]
    assert len(sample(rows, 99)) == 23
    assert [r["id"] for r in sample(rows[:20], 3)] == ["0", "1", "2"]


def test_the_check_scores_each_tool_and_each_kind():
    from dndllm.toolchat.check import scores_by

    def row(kind, expected, tool, right, passed, app):
        return dict(kind=kind, expected_tool=expected, tool=tool, right_tool=right,
                    passed=passed, app_rule=app)

    rows = [
        row("rules", "search", "ask", True, True, True),  # better begun than the recording
        row("rules", "ask", "search", False, False, True),
        row("facts", "search", "search", True, True, True),
    ]
    assert scores_by("kind", rows)["rules"] == {
        "count": 2, "tool_call": 1.0, "same_tool": 0.0, "right_tool": 0.5, "answer": 0.5,
        "app_rule": 1.0,
    }
    assert list(scores_by("expected_tool", rows)) == ["ask", "search"]
    assert scores_by("expected_tool", rows)["search"]["same_tool"] == 0.5


def test_an_answer_that_says_a_wrong_value_first_fails_the_check():
    from dndllm.toolchat.check import judged

    row = {"asked": "str", "name": "Bael", "facts": [["24"]]}
    assert judged(row, "Strength 17. > STR 24") == {"passed": False, "app_rule": True}
    assert judged(row, "Strength 24.") == {"passed": True, "app_rule": True}


# --- kinds read more often ---


def _repeating(tmp_path, repeat):
    path = make_toolchat_run(tmp_path, toolchat_repeat=repeat)
    cfg = load_config(path)
    write_conversations(cfg.toolchat, kind=lambda i: "rules" if i in (0, 5, 6) else "facts")
    return cfg


def test_a_repeated_kind_is_read_so_often_and_scored_once(tmp_path):
    cfg = _repeating(tmp_path, {"rules": 3})
    tok = load_tokenizer(cfg.tokenizer_dir)
    chats = open_toolchat(cfg, tok, None)
    ids = (chats.train.windows & ID_BITS).flatten().tolist()
    text = tok.decode(ids, skip_special_tokens=False)
    assert [text.count(f"the gate {i}.") for i in (4, 5, 6, 7)] == [1, 3, 3, 1]
    assert chats.train_count == 9 and [r["id"] for r in chats.held_rows] == ["c0", "c1", "c2"]
    held = tok.decode((chats.held.windows & ID_BITS).flatten().tolist(), skip_special_tokens=False)
    assert held.count("the gate 0.") == 1


def test_repeating_an_unknown_kind_is_refused(tmp_path):
    cfg = _repeating(tmp_path, {"lists": 2})
    with pytest.raises(TrainingError, match="lists"):
        open_toolchat(cfg, load_tokenizer(cfg.tokenizer_dir), None)


@pytest.mark.parametrize("repeat", [{"rules": 0}, {"rules": 1.5}, {"rules": True}, ["rules"], 2])
def test_a_bad_repeat_is_refused(tmp_path, repeat):
    with pytest.raises(ConfigError, match="toolchat_repeat"):
        load_config(make_toolchat_run(tmp_path, toolchat_repeat=repeat))


def test_repeating_makes_another_run(tmp_path):
    plain = identity(load_config(make_toolchat_run(tmp_path)))
    assert not [key for key in plain if "repeat" in key]
    assert identity(_repeating(tmp_path, {"rules": 2})) != plain

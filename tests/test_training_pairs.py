"""Stage 3: training on Q&A pairs (spec instruction-tuning; design D2–D8)."""

import json

import numpy as np
import pytest
import torch
import torch.nn.functional as F

from dndllm.tokenizer.train import load_tokenizer
from dndllm.training import loop
from dndllm.training.checkpoints import check_identity
from dndllm.training.config import TrainingError, load_config
from dndllm.training.data import BLOCK, open_mix
from dndllm.training.loop import identity, train, window_losses
from dndllm.training.pairs import (
    ID_BITS,
    NOT_COUNTED,
    Conversation,
    conversations,
    load_pairs,
    open_pairs,
    pack,
    prompt_text,
    system_line,
)
from dndllm.training.samples import answer
from dndllm.training.tracking import _numbers
from tests.model_fixtures import tiny_tokenizer
from tests.training_fixtures import default_pairs, make_pairs_run, make_run, pair_row, write_pairs

# --- identity (spec: Pairs file is part of the run) ---


def test_a_changed_pairs_file_is_refused_naming_it(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    before = identity(cfg)
    write_pairs(cfg.pairs, default_pairs(61))
    with pytest.raises(TrainingError, match="pairs file"):
        check_identity(before, identity(cfg))


def test_the_same_pairs_file_moved_is_accepted(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    before = identity(cfg)
    moved = cfg.pairs.rename(tmp_path / "elsewhere.parquet")
    cfg = load_config(make_pairs_run(tmp_path, pairs=str(moved)))
    check_identity(before, identity(cfg))


def test_a_run_without_pairs_keeps_its_identity(tmp_path):
    keys = identity(load_config(make_run(tmp_path)))
    assert not [key for key in keys if "pairs" in key]


# --- conversations (spec: Chat format; design D2) ---


@pytest.mark.parametrize(
    "system,edition,line",
    [
        ("D&D 5e", "2024", "D&D 5e 2024"),
        ("D&D 5e", "2014", "D&D 5e 2014"),
        ("D&D 5e", "both", "D&D 5e 2014 and 2024"),
        ("Cosmere", "", "Cosmere"),
    ],
)
def test_system_line(system, edition, line):
    assert system_line(system, edition) == line


def test_prompt_text_is_the_chat_format_up_to_the_answer():
    assert prompt_text("D&D 5e", "2024", "What is a goblin's AC?") == (
        "<|im_start|>system\nD&D 5e 2024<|im_end|>\n"
        "<|im_start|>user\nWhat is a goblin's AC?<|im_end|>\n"
        "<|im_start|>assistant\n"
    )


def test_conversation_counts_only_the_answer_and_its_end_marker():
    tok = tiny_tokenizer()
    pair = {"system": "D&D 5e", "edition": "both", "question": "the goblin?"}
    (conv,) = conversations(tok, [{**pair, "answer": "the goblin guards the gate"}])
    text = tok.decode(conv.ids.tolist(), skip_special_tokens=False)
    assert text == (
        "<|im_start|>system\nD&D 5e 2014 and 2024<|im_end|>\n<|im_start|>user\nthe goblin?"
        "<|im_end|>\n<|im_start|>assistant\nthe goblin guards the gate<|im_end|>\n<|endoftext|>"
    )
    counted = conv.ids[conv.counts]
    assert tok.decode(counted.tolist(), skip_special_tokens=False) == (
        "the goblin guards the gate<|im_end|>"
    )
    prompt = tok.encode(prompt_text("D&D 5e", "both", "the goblin?")).ids
    assert conv.ids[: len(prompt)].tolist() == prompt  # what the model is asked later


# --- loading (spec: Quiz pairs are never trained on, Held-out pairs; design D5) ---


def test_load_refuses_a_missing_file(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    cfg.pairs.unlink()
    with pytest.raises(TrainingError, match="pairs.parquet"):
        load_pairs(cfg)


def test_load_refuses_quiz_pairs(tmp_path):
    rows = [*default_pairs(), pair_row("q1", "What?", "That.", set="quiz")]
    with pytest.raises(TrainingError, match="quiz"):
        load_pairs(load_config(make_pairs_run(tmp_path, rows)))


def test_load_refuses_a_file_without_pairs(tmp_path):
    with pytest.raises(TrainingError, match="no training pairs"):
        load_pairs(load_config(make_pairs_run(tmp_path, [])))


def test_load_refuses_when_no_document_is_held_out(tmp_path):
    rows = default_pairs(2)
    with pytest.raises(TrainingError, match="pairs_holdout"):
        load_pairs(load_config(make_pairs_run(tmp_path, rows, pairs_holdout=0.001)))


def test_held_out_documents_are_seeded_and_never_split(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    train, held, _ = load_pairs(cfg)
    again_train, again_held, _ = load_pairs(cfg)
    assert [p["id"] for p in held] == [p["id"] for p in again_held]
    assert not {p["doc_id"] for p in train} & {p["doc_id"] for p in held}
    assert len(train) + len(held) == len(default_pairs())
    assert len({p["doc_id"] for p in held}) == 6  # 10% of 60 documents
    other = load_config(make_pairs_run(tmp_path / "b", seed=8))
    assert [p["id"] for p in load_pairs(other)[1]] != [p["id"] for p in held]


# --- packing (spec: Packed conversations; design D3) ---


def _conv(n: int, first_counted: int, start: int = 10) -> Conversation:
    import numpy as np

    ids = np.arange(n, dtype=np.int32) + start
    return Conversation(ids, np.arange(n) >= first_counted)


def test_conversations_are_packed_whole_and_padding_does_not_count():
    convs = [_conv(5, 3, 10), _conv(6, 4, 20), _conv(4, 2, 30), _conv(9, 6, 40)]
    packed = pack(convs, context=10, eos=0, seed=1)
    windows = [[int(t) & 0xFFFF for t in w] for w in packed.windows]
    assert all(len(w) == 11 for w in windows)
    flat = [t for w in windows for t in w]
    assert sorted(t for t in flat if t) == sorted(t for c in convs for t in c.ids.tolist())
    for c in convs:  # each conversation whole and in order inside one window
        ids = c.ids.tolist()
        assert any(
            w[i : i + len(ids)] == ids for w in windows for i in range(len(w) - len(ids) + 1)
        )
    pad = [int(t) for w in packed.windows for t in w if int(t) & 0xFFFF == 0]
    assert pad and all(t & NOT_COUNTED for t in pad)
    counted = sum(not int(t) & NOT_COUNTED for w in packed.windows for t in w)
    assert counted == sum(int(c.counts.sum()) for c in convs)
    assert packed.too_long == 0


def test_a_conversation_longer_than_a_window_is_left_out_and_counted():
    packed = pack([_conv(5, 3), _conv(12, 8)], context=10, eos=0, seed=1)
    assert packed.too_long == 1 and len(packed.windows) == 1


def test_packing_is_seeded():
    convs = [_conv(3 + i % 4, 2) for i in range(20)]
    a, b = pack(convs, 10, 0, seed=1), pack(convs, 10, 0, seed=1)
    c = pack(convs, 10, 0, seed=2)
    assert a.windows.tolist() == b.windows.tolist()
    assert a.windows.tolist() != c.windows.tolist()


# --- the pairs stream in the mix (spec: Pairs in the training config, Every pair read equally
# often; design D3, D6) ---


def _mix(cfg):
    pairs = open_pairs(cfg, load_tokenizer(cfg.tokenizer_dir))
    return open_mix(cfg, pairs.train.windows), pairs


def test_block_counts_follow_the_pairs_share(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path, pairs_share=0.8, game_share=0.5))
    mix, _ = _mix(cfg)
    per_block = {s.name: s.per_block for s in mix.streams}
    assert per_block["pairs"] == 800
    assert per_block["game"] == 100  # half of the 20% text
    assert sum(per_block.values()) == BLOCK


def test_one_pass_reads_every_pair_window_once(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path, pairs_share=0.8))
    mix, pairs = _mix(cfg)
    windows = mix.windows(0, BLOCK)
    flagged = windows[(windows & NOT_COUNTED).any(axis=1)]  # pairs windows only
    n = len(pairs.train.windows)
    first_pass = {w.tobytes() for w in flagged[:n]}
    assert len(first_pass) == n
    assert first_pass == {w.astype(windows.dtype).tobytes() for w in pairs.train.windows}


def test_without_pairs_the_window_sequence_is_unchanged(tmp_path):
    cfg = load_config(make_run(tmp_path))
    windows = open_mix(cfg).windows(0, 50)
    assert windows.dtype == np.uint16  # text only: no counted-token marks
    assert open_mix(cfg, None).windows(0, 50).tobytes() == windows.tobytes()


def test_open_pairs_reports_what_it_packed(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    pairs = open_pairs(cfg, load_tokenizer(cfg.tokenizer_dir))
    assert pairs.train_pairs + len(pairs.held_rows) == len(default_pairs())
    assert len(pairs.train.windows) == pairs.train_pairs  # one tiny conversation per window
    assert pairs.train.too_long == pairs.held.too_long == 0
    assert pairs.held_by_system == {"D&D 5e": len(pairs.held_rows)}
    assert pairs.held_rows and all(r["doc_id"] for r in pairs.held_rows)


# --- training with pairs (spec: Answer-only loss, Held-out pairs, Answer samples; design D4, D5,
# D8) ---


IGNORE = -100


def test_masked_positions_do_not_change_the_loss():
    torch.manual_seed(0)
    logits = torch.randn(3, 5, 11)
    targets = torch.randint(0, 11, (3, 5))
    targets[0, :3] = IGNORE
    targets[2, 1] = IGNORE
    changed = logits.clone()
    changed[0, :3] = torch.randn(3, 11)
    changed[2, 1] = torch.randn(11)
    assert torch.equal(window_losses(logits, targets), window_losses(changed, targets))


def test_each_window_is_the_mean_over_its_counted_tokens():
    torch.manual_seed(1)
    logits = torch.randn(2, 4, 7)
    targets = torch.randint(0, 7, (2, 4))
    targets[0, :3] = IGNORE  # one counted token in the first window, four in the second
    per_token = F.cross_entropy(
        logits.flatten(0, 1), targets.flatten().clamp(min=0), reduction="none"
    )
    per_token = per_token.view(2, 4)
    expected = torch.stack([per_token[0, 3], per_token[1].mean()])
    assert torch.allclose(window_losses(logits, targets), expected)


def _run(path, **options):
    lines: list[str] = []
    result = train(load_config(path), device="cpu", say=lines.append, **options)
    return result, lines


def _log(path):
    file = load_config(path).run_dir / "metrics.jsonl"
    return [json.loads(line) for line in file.read_text().splitlines()]


def _weights(path):
    from dndllm.training.checkpoints import latest

    return torch.load(latest(load_config(path).run_dir), weights_only=True)["model"]


@pytest.fixture
def pairs_path(tmp_path):
    return make_pairs_run(
        tmp_path / "a",
        sample_questions=[{"system": "D&D 5e", "edition": "2024", "question": "the gold 3?"}],
        answer_tokens=8,
    )


def test_logged_loss_is_the_mean_of_window_means_checked_by_hand(pairs_path):
    _run(pairs_path, stop_at=3)
    cfg = load_config(pairs_path)
    model = loop.Qwen3(cfg.model)
    model.load_state_dict(_weights(pairs_path))
    mix, _ = _mix(cfg)
    windows = torch.tensor(mix.windows(3 * 4, 4).astype(np.int64))
    ids, counted = windows & ID_BITS, (windows & NOT_COUNTED) == 0
    targets = torch.where(counted[:, 1:], ids[:, 1:], IGNORE)
    with torch.no_grad():
        log_chance = F.log_softmax(model(ids[:, :-1]), dim=-1)
    token_loss = -log_chance.gather(-1, targets.clamp(min=0)[..., None])[..., 0]
    mask = targets != IGNORE
    by_hand = ((token_loss * mask).sum(1) / mask.sum(1)).mean().item()
    _run(pairs_path, stop_at=4)
    train_rows = [r for r in _log(pairs_path) if r["kind"] == "train"]
    assert train_rows[3]["loss"] == pytest.approx(by_hand, rel=1e-5)


def test_validation_scores_the_held_out_pairs(pairs_path):
    _, lines = _run(pairs_path)
    val = [r for r in _log(pairs_path) if r["kind"] == "val"]
    assert all("pairs" in r["losses"] for r in val)
    assert val[-1]["losses"]["pairs"] < val[0]["losses"]["pairs"]
    assert any("held-out pairs" in line for line in lines)
    numbers = _numbers({"kind": "val", "step": 5, "losses": val[0]["losses"]})
    assert "held_out/pairs" in numbers


def test_answer_samples_show_question_expected_and_answer(pairs_path):
    _, lines = _run(pairs_path)
    samples = [r for r in _log(pairs_path) if r["kind"] == "sample"]
    answers = samples[0]["samples"]
    assert answers[0]["prompt"] == "D&D 5e 2024: the gold 3?"
    assert answers[0]["text"].startswith(" → ")
    held = [s for s in answers if "expected" in s]
    assert 1 <= len(held) <= 4
    later = [s for s in samples[-1]["samples"] if "expected" in s]
    assert [s["prompt"] for s in later] == [s["prompt"] for s in held]  # same pairs each time
    assert any("the gold 3?" in line for line in lines)


def test_answering_is_greedy_repeatable_and_leaves_the_weights(pairs_path):
    cfg = load_config(pairs_path)
    tok = load_tokenizer(cfg.tokenizer_dir)
    model = loop.Qwen3(cfg.model)
    before = {k: v.clone() for k, v in model.state_dict().items()}
    prompt = "<|im_start|>user\nthe gold?<|im_end|>\n<|im_start|>assistant\n"
    first = answer(model, tok, prompt, 8, cfg.model.context, "cpu")
    assert answer(model, tok, prompt, 8, cfg.model.context, "cpu") == first
    for name, value in model.state_dict().items():
        assert torch.equal(value, before[name]), name


def test_answering_stops_at_the_end_of_turn_marker(pairs_path):
    cfg = load_config(pairs_path)
    tok = load_tokenizer(cfg.tokenizer_dir)
    end = tok.token_to_id("<|im_end|>")
    gold = tok.encode("gold", add_special_tokens=False).ids[0]
    calls = []

    def model(ids):  # says "gold" twice, then the end marker, then "gold" forever
        calls.append(1)
        scores = torch.zeros(1, ids.shape[1], cfg.model.vocab_size)
        scores[0, -1, end if len(calls) == 3 else gold] = 1.0
        return scores

    assert answer(model, tok, "the", 8, cfg.model.context, "cpu") == tok.decode([gold, gold])


def test_answering_keeps_no_gradients(pairs_path):
    """Answer samples during training must not build a graph per token (GPU memory)."""
    cfg = load_config(pairs_path)
    tok = load_tokenizer(cfg.tokenizer_dir)
    seen = []

    def model(ids):
        seen.append(torch.is_grad_enabled())
        return torch.zeros(1, ids.shape[1], cfg.model.vocab_size)

    answer(model, tok, "the", 3, cfg.model.context, "cpu")
    assert seen and not any(seen)


def test_start_report_names_what_is_trained_and_held_out(pairs_path):
    _, lines = _run(pairs_path, stop_at=1)
    text = "\n".join(lines)
    assert "pairs: " in text and "held out" in text and "passes" in text
    assert "too long" in text


def test_stopped_and_continued_with_pairs_equals_uninterrupted(pairs_path, tmp_path):
    other = make_pairs_run(
        tmp_path / "b",
        sample_questions=[{"system": "D&D 5e", "edition": "2024", "question": "the gold 3?"}],
        answer_tokens=8,
    )
    for step in (3, 7):
        _run(pairs_path, stop_at=step)
    _run(pairs_path)
    _run(other)
    kept = ("step", "loss", "lr", "grad_norm", "losses")
    numbers = [
        [tuple(r.get(k) for k in kept) for r in _log(p) if r["kind"] != "start"]
        for p in (pairs_path, other)
    ]
    assert numbers[0] == numbers[1]
    for name, value in _weights(pairs_path).items():
        assert torch.equal(value, _weights(other)[name]), name


def test_a_pairs_run_in_mlflow_shows_scores_answers_and_expected(tmp_path, monkeypatch):
    from dndllm.training import tracking
    from tests.test_training_tracking import FakeMlflow

    server = FakeMlflow()
    monkeypatch.setattr(tracking, "connect", lambda uri: server)
    path = make_pairs_run(
        tmp_path,
        mlflow_tracking_uri="http://mlflow.test",
        mlflow_experiment="instruct",
        sample_questions=[{"system": "Cosmere", "edition": "", "question": "the gate?"}],
        answer_tokens=4,
    )
    _run(path)
    (sent,) = server.runs.values()
    assert server.steps("held_out/pairs") == [0, 5, 10, 12]
    assert sent.params["pairs_share"] == "0.5"
    last = sent.files["samples/step-000000012.txt"]
    assert "[Cosmere: the gate?] → " in last and "expected:" in last


def test_the_hold_out_is_independent_of_the_document_builds_ranking():
    """The document builds hold out the documents ranked lowest by sha256(seed:id), so a pairs
    file only has documents ranked high under that hash; the pairs hold-out must not care."""
    from dndllm.documents import rank
    from dndllm.training.pairs import held_out_documents

    docs = [f"doc{i}" for i in range(4000)]
    high = set(sorted(docs, key=lambda d: rank(1234, d))[2000:])  # what a build leaves for training
    held = held_out_documents(1234, high, 0.02)
    assert len(held) == 40
    spread = sorted(high, key=lambda d: rank(1234, d))
    assert any(spread.index(d) < 1000 for d in held) and any(spread.index(d) >= 1000 for d in held)


def test_a_conversation_exactly_one_window_long_fills_it():
    packed = pack([_conv(11, 6, 10), _conv(3, 1, 30)], context=10, eos=0, seed=1)
    assert packed.too_long == 0 and len(packed.windows) == 2
    full = next(w for w in packed.windows if (w & ID_BITS)[0] == 10)
    assert (full & ID_BITS).tolist() == list(range(10, 21))  # no room for padding


def test_no_training_pair_fitting_a_window_is_refused(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    tok = load_tokenizer(cfg.tokenizer_dir)
    long_rows = [pair_row(f"d{i}", f"the gold {i} " * 20 + "?", "the gate.") for i in range(30)]
    cfg = load_config(make_pairs_run(tmp_path / "long", long_rows))
    with pytest.raises(TrainingError, match="no training pair fits a window of 65 tokens"):
        open_pairs(cfg, tok)


# --- twins of held-out pairs (spec: Held-out pairs, Twin pairs of other documents) ---


def test_a_twin_of_a_held_out_pair_in_another_document_is_not_trained_on(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    _, held = load_pairs(cfg)[:2]
    twin = held[0]
    rows = [
        *default_pairs(),
        pair_row("other", twin["question"].upper() + "  ", " " + twin["answer"]),  # same pair
        pair_row("other2", twin["question"], "Something else."),  # same question, other answer
    ]
    cfg = load_config(make_pairs_run(tmp_path / "twins", rows))
    train, held, twins = load_pairs(cfg)
    assert twins == 1
    assert "other" not in {p["doc_id"] for p in train + held}
    assert "other2" in {p["doc_id"] for p in train}


def test_the_start_report_counts_the_twins(tmp_path):
    cfg = load_config(make_pairs_run(tmp_path))
    twin = load_pairs(cfg)[1][0]
    rows = [*default_pairs(), pair_row("other", twin["question"], twin["answer"])]
    path = make_pairs_run(tmp_path / "twins", rows)
    _, lines = _run(path, stop_at=1)
    assert any("1 left out as twins of held-out pairs" in line for line in lines)

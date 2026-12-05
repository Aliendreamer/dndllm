import torch

from dndllm.trial_run.text import CharVocab, load_text


def test_bundled_text_loads_without_source_header():
    text = load_text()
    assert len(text) > 250_000
    assert not text.startswith("#")
    assert "King Peter" in text


def test_vocab_round_trips_text():
    text = load_text()
    vocab = CharVocab.from_text(text)
    sample = text[:500]
    ids = vocab.encode(sample)
    assert ids.dtype == torch.long
    assert int(ids.max()) < vocab.size
    assert vocab.decode(ids) == sample


def test_vocab_is_small_and_deterministic():
    text = load_text()
    a, b = CharVocab.from_text(text), CharVocab.from_text(text)
    assert a.chars == b.chars
    assert 40 < a.size < 120

from collections import Counter

import pytest

from dndllm.dnd.build import collect_documents
from dndllm.dnd.config import parse_config
from dndllm.dnd.holdout import assign, largest_remainder
from tests.dnd_fixtures import config_dict, make_large_folder


@pytest.fixture
def large(tmp_path):
    root, books = make_large_folder(tmp_path / "canonical")
    cfg = parse_config(config_dict(root, tmp_path / "out", books=books))
    docs, _ = collect_documents(cfg)
    return cfg, docs


def _assign(cfg, docs, existing=None):
    return assign(docs, existing or {}, cfg.seed, cfg.val_fraction, cfg.quiz_fraction)


def test_largest_remainder_hits_the_total_and_spreads():
    assert largest_remainder(12, {"Lore": 300, "Spell": 150, "Rule": 150}) == {
        "Lore": 6,
        "Spell": 3,
        "Rule": 3,
    }
    split = largest_remainder(3, {"a": 10, "b": 10, "c": 10, "d": 1})
    assert sum(split.values()) == 3 and split["d"] == 0


def test_sizes_are_in_the_spec_range_and_every_book_has_both_sets(large):
    cfg, docs = large
    assignments, missing = _assign(cfg, docs)
    sets = Counter(assignments.values())
    assert 0.015 <= sets["val"] / len(docs) <= 0.025
    assert 0.04 <= sets["quiz"] / len(docs) <= 0.06
    for book in {d["book"] for d in docs}:
        ids = {d["id"] for d in docs if d["book"] == book}
        assert {assignments[i] for i in ids} == {"val", "quiz", "train"}
    assert missing == []


def test_hold_outs_are_spread_over_types(large):
    cfg, docs = large
    assignments, _ = _assign(cfg, docs)
    val_types = {d["type"] for d in docs if assignments.get(d["id"]) == "val"}
    assert len(val_types) >= 4


def test_quiz_never_takes_an_entity_with_failed_checks(large):
    cfg, docs = large
    assignments, _ = _assign(cfg, docs)
    assert all(not d["checks_failed"] for d in docs if assignments.get(d["id"]) == "quiz")


def test_assignment_is_seeded_and_independent_of_document_order(large):
    cfg, docs = large
    assert _assign(cfg, docs) == _assign(cfg, list(reversed(docs)))
    assert (
        _assign(cfg, docs)[0]
        != assign(docs, {}, cfg.seed + 1, cfg.val_fraction, cfg.quiz_fraction)[0]
    )


def test_rebuild_keeps_every_assignment(large):
    cfg, docs = large
    first, _ = _assign(cfg, docs)
    again, _ = _assign(cfg, docs, existing=first)
    assert again == first


def test_a_new_book_keeps_earlier_assignments_and_lists_only_grow(tmp_path, large):
    cfg, docs = large
    first, _ = _assign(cfg, docs)
    _, more_books = make_large_folder(tmp_path / "canonical", n_books=4)
    cfg4 = parse_config(config_dict(cfg.source_dir, tmp_path / "out", books=more_books))
    docs4, _ = collect_documents(cfg4)
    second, _ = _assign(cfg4, docs4, existing=first)
    assert all(second[i] == s for i, s in first.items())
    assert len(second) > len(first)
    new_ids = {d["id"] for d in docs4 if d["book"] == "BK3"}
    assert {second[i] for i in new_ids} == {"val", "quiz", "train"}


def test_a_removed_entity_is_reported_missing_and_kept(large):
    cfg, docs = large
    first, _ = _assign(cfg, docs)
    gone = next(i for i in first)
    second, missing = _assign(cfg, [d for d in docs if d["id"] != gone], existing=first)
    assert missing == [gone] and second[gone] == first[gone]

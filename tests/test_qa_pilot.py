from collections import Counter

import pytest

from dndllm.documents import BuildError
from dndllm.qa.build import build_pairs
from dndllm.qa.config import load_config
from dndllm.qa.pilot import PILOT_FILE, format_pilot, pilot_sample, run_pilot
from dndllm.qa.sources import load_sources
from tests.qa_fixtures import doc as make_doc
from tests.qa_fixtures import write_setup
from tests.test_qa_build import FakeClient


def test_sample_covers_every_input_and_is_stable(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    docs = load_sources(cfg).docs
    sample = pilot_sample(docs, 6, seed=7)
    assert Counter(d["source"] for d in sample) == {"dnd": 2, "cosmere": 2, "dnd_5etools": 2}
    assert len({d["type"] for d in sample if d["source"] == "dnd"}) == 2
    assert [d["id"] for d in pilot_sample(docs, 6, seed=7)] == [d["id"] for d in sample]
    assert len(pilot_sample(docs, 99, seed=7)) == len(docs)


def test_pilot_writes_a_readable_file_and_estimates_the_full_run(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    result = run_pilot(cfg, FakeClient(), sample=4)
    text = (cfg.out_dir / PILOT_FILE).read_text()
    for doc in result.docs:
        assert doc["text"] in text
    assert "kept" in text and "dropped: unsupported fact" in text and "It costs 999 gold." in text
    summary = format_pilot(result, str(cfg.out_dir / PILOT_FILE))
    assert "pilot: 4 documents" in summary
    assert "dropped: unsupported fact 4" in summary
    assert "100 output tokens/s" in summary
    assert "estimated full run:" in summary


def test_the_full_build_reuses_the_pilot_replies(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    run_pilot(cfg, FakeClient(), sample=4)
    client = FakeClient()
    result = build_pairs(cfg, client)
    assert len(client.asked) == 6 and result.stats["documents from storage"] == 4


def _many_fivetools_docs() -> list[dict]:
    """Five adventures and four other books, 20 documents each, plus D&D documents."""
    docs = []
    for b in range(9):
        kind = "adventure" if b < 5 else "setting"
        for n in range(20):
            body = f"Part {n}\nSection {n} of book {b} says something long enough here."
            docs.append(
                make_doc(
                    f"b{b}.{n}",
                    body,
                    source="dnd_5etools",
                    book=f"B{b}",
                    book_title=f"Book {b}",
                    book_kind=kind,
                    etype="Section",
                )
            )
    rules = [make_doc(f"dnd.{n}", f"Rule {n}\nSome rule text.", etype="Rule") for n in range(30)]
    return docs + rules


def test_one_input_sample_is_three_fifths_adventure_from_many_books():
    five = [d for d in _many_fivetools_docs() if d["source"] == "dnd_5etools"]
    sample = pilot_sample(five, 50, seed=7)
    assert len(sample) == 50 and {d["source"] for d in sample} == {"dnd_5etools"}
    kinds = Counter(d["book_kind"] for d in sample)
    assert kinds == {"adventure": 30, "setting": 20}
    books = Counter(d["book"] for d in sample)
    assert len(books) == 9 and max(books.values()) == 6  # round-robin: 30/5 and 20/4


def test_one_input_pilot_estimates_that_input_only(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    result = run_pilot(cfg, FakeClient(), sample=2, source="dnd_5etools")
    assert {d["source"] for d in result.docs} == {"dnd_5etools"}
    five = [d for d in load_sources(cfg).docs if d["source"] == "dnd_5etools"]
    assert result.all_tokens == sum(d["est_tokens"] for d in five)


def test_an_input_without_documents_fails(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    with pytest.raises(BuildError, match="nowhere"):
        run_pilot(cfg, FakeClient(), source="nowhere")


def test_a_short_group_leaves_its_share_to_the_next():
    five = [d for d in _many_fivetools_docs() if d["source"] == "dnd_5etools"]
    few = [d for d in five if d["book_kind"] != "adventure"] + five[:2]  # 2 adventure docs
    sample = pilot_sample(few, 10, seed=7)
    assert Counter(d["book_kind"] for d in sample) == {"adventure": 2, "setting": 8}
    only_adventures = [d for d in five if d["book_kind"] == "adventure"]
    assert len(pilot_sample(only_adventures, 50, seed=7)) == 50
    few_other = [d for d in five if d["book_kind"] == "adventure"] + few[:3]  # 3 setting docs
    sample = pilot_sample(few_other, 10, seed=7)
    assert Counter(d["book_kind"] for d in sample) == {"adventure": 7, "setting": 3}

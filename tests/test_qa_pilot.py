from dndllm.qa.build import build_pairs
from dndllm.qa.config import load_config
from dndllm.qa.pilot import PILOT_FILE, format_pilot, pilot_sample, run_pilot
from dndllm.qa.sources import load_sources
from tests.qa_fixtures import write_setup
from tests.test_qa_build import FakeClient


def test_sample_covers_both_systems_and_is_stable(tmp_path):
    cfg = load_config(write_setup(tmp_path))
    docs = load_sources(cfg).docs
    sample = pilot_sample(docs, 4, seed=7)
    assert len(sample) == 4
    assert {d["system"] for d in sample} == {"D&D 5e", "Cosmere"}
    assert len({d["type"] for d in sample if d["system"] == "D&D 5e"}) == 2
    assert [d["id"] for d in pilot_sample(docs, 4, seed=7)] == [d["id"] for d in sample]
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
    assert len(client.asked) == 2 and result.stats["documents from storage"] == 4

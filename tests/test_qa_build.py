import json

import pyarrow.parquet as pq
import pytest

from dndllm.qa.build import QUIZ_FILE, TRAIN_FILE, build_pairs
from dndllm.qa.client import ModelError, Reply
from dndllm.qa.config import load_config
from tests.qa_fixtures import ASH_WOLF_ID, write_setup


class FakeClient:
    """Answers with pairs built from the document's own sentences, plus one invented pair.

    Questions name the book title of the document's header line, unless `titled` is off.
    """

    def __init__(self, fail_after: int | None = None, broken: bool = False, titled: bool = True):
        self.asked: list[str] = []
        self.fail_after = fail_after
        self.broken = broken  # reply with cut-off JSON
        self.titled = titled

    def ask(self, system: str, user: str) -> Reply:
        if self.fail_after is not None and len(self.asked) >= self.fail_after:
            raise ModelError("cannot reach the model at http://localhost:1 (refused)")
        self.asked.append(user)
        header, body = user.split("\n\n", 1)
        book = f" in {header.split(' · ')[1]}" if self.titled else ""
        lines = [line for line in body.split("\n") if len(line) > 20]
        pairs = [
            {
                "question": f"What does the text say about {line[:20]}{book}?",
                "answer": line,
                "quote": line,
            }
            for line in lines[:2]
        ]
        made_up = {"question": f"Made up{book}?", "answer": "It costs 999 gold.", "quote": lines[0]}
        pairs.append(made_up)
        if self.broken:
            return Reply(
                '{"pairs": [', output_tokens=50, seconds=1.0, gen_seconds=0.5, complete=False
            )
        return Reply(json.dumps({"pairs": pairs}), output_tokens=50, seconds=1.0, gen_seconds=0.5)


@pytest.fixture
def cfg(tmp_path):
    return load_config(write_setup(tmp_path))


def _read(cfg, name):
    return pq.read_table(cfg.out_dir / name).to_pylist()


def test_build_writes_tagged_training_and_quiz_pairs(cfg):
    result = build_pairs(cfg, FakeClient())
    train, quiz = _read(cfg, TRAIN_FILE), _read(cfg, QUIZ_FILE)
    assert {p["doc_id"] for p in quiz} == {"phb.frost", "vh.tower"}
    assert "phb.frost" not in {p["doc_id"] for p in train}
    assert not {"xphb.campfire", "alpha.secret"} & {p["doc_id"] for p in train + quiz}
    goat = [p for p in train if p["doc_id"] == "xphb.goat"]
    assert {p["origin"] for p in goat} == {"template", "llm"}
    stat = next(p for p in goat if p["field"] == "ac")
    assert stat["style"] == "stat" and stat["quote"] == ""
    llm = next(p for p in goat if p["origin"] == "llm")
    assert llm["style"] == "explain" and llm["quote"] and llm["id"].startswith("xphb.goat.q.")
    assert (llm["system"], llm["edition"], llm["book"]) == ("D&D 5e", "2024", "XPHB")
    cosmere = next(p for p in train if p["doc_id"] == "alpha.rules")
    assert (cosmere["system"], cosmere["setting"], cosmere["origin"]) == (
        "Cosmere",
        "Stormlight",
        "llm",
    )
    assert result.stats["unsupported fact"] == 10  # one invented pair per asked document
    assert result.stats["documents asked"] == 10 and result.stats["documents from storage"] == 0
    assert len(result.pairs) == len(train) + len(quiz)


def test_rebuild_from_storage_is_byte_identical_and_asks_nothing(cfg):
    build_pairs(cfg, FakeClient())
    first = [(cfg.out_dir / n).read_bytes() for n in (TRAIN_FILE, QUIZ_FILE)]
    again = FakeClient()
    result = build_pairs(cfg, again)
    assert again.asked == []
    assert result.stats["documents from storage"] == 10
    assert [(cfg.out_dir / n).read_bytes() for n in (TRAIN_FILE, QUIZ_FILE)] == first


def test_a_new_model_asks_again(tmp_path):
    build_pairs(load_config(write_setup(tmp_path)), FakeClient())
    cfg = load_config(write_setup(tmp_path, model="other-model"))
    client = FakeClient()
    build_pairs(cfg, client)
    assert len(client.asked) == 10


def test_model_error_keeps_stored_replies_and_writes_no_pairs(cfg):
    with pytest.raises(ModelError, match="localhost:1"):
        build_pairs(cfg, FakeClient(fail_after=2))
    assert not (cfg.out_dir / TRAIN_FILE).exists()
    client = FakeClient()
    build_pairs(cfg, client)
    assert len(client.asked) == 8  # the first two came from storage


def test_pair_ids_are_unique_and_questions_stored_once_per_document(cfg):
    result = build_pairs(cfg, FakeClient())
    ids = [p["id"] for p in result.pairs]
    assert len(ids) == len(set(ids))
    per_doc = {(p["doc_id"], p["question"].lower()) for p in result.pairs}
    assert len(per_doc) == len(result.pairs)


def test_a_broken_reply_is_not_stored_so_the_next_run_asks_again(cfg):
    result = build_pairs(cfg, FakeClient(broken=True))
    assert result.stats["bad reply"] == 10
    client = FakeClient()
    build_pairs(cfg, client)
    assert len(client.asked) == 10


def test_pairs_carry_their_document_book_kind(cfg):
    pairs = build_pairs(cfg, FakeClient()).pairs
    kinds = {p["doc_id"]: p["book_kind"] for p in pairs}
    assert kinds["xphb.goat"] == "core" and kinds["alpha.rules"] == "core"
    assert kinds["vh.town"] == kinds["vh.tower"] == "adventure"
    assert kinds["zen.intro"] == "setting"
    goat = {p["origin"] for p in pairs if p["doc_id"] == "xphb.goat"}
    assert goat == {"template", "llm"}  # template pairs carry it too
    vh = [p for p in pairs if p["doc_id"] == "vh.town"]
    assert vh and all(p["origin"] == "llm" for p in vh)  # 5etools: model pairs only


def test_only_adventure_documents_need_the_title(cfg):
    result = build_pairs(cfg, FakeClient(titled=False))
    docs = {p["doc_id"] for p in result.pairs}
    assert not {"vh.town", "vh.tower"} & docs
    assert {"zen.intro", "alpha.rules", "xphb.goat"} <= docs
    # vh.town and vh.tower: two pairs each from their sentences, plus the invented one
    assert result.stats["question without the adventure's title"] == 6


def test_adventure_replies_are_stored_under_the_adventure_prompt(cfg):
    build_pairs(cfg, FakeClient())
    lines = (cfg.out_dir / "cache" / "replies.jsonl").read_text().splitlines()
    versions = {json.loads(line)["doc_id"]: json.loads(line)["prompt_version"] for line in lines}
    assert versions["vh.town"] == "adventure-3" and versions["zen.intro"] == 4


def test_a_5etools_entry_gets_template_pairs_from_its_fields(cfg):
    pairs = build_pairs(cfg, FakeClient()).pairs
    wolf = {
        p["field"]: p for p in pairs if p["doc_id"] == ASH_WOLF_ID and p["origin"] == "template"
    }
    assert {"ac", "hp", "cr", "size", "type", "alignment", "speed"} <= wolf.keys()
    assert "13" in wolf["ac"]["answer"] and wolf["ac"]["book_kind"] == "bestiary"
    sections = [p for p in pairs if p["doc_id"] == "vh.town" and p["origin"] == "template"]
    assert sections == []

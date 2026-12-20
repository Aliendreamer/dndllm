"""The third set: more rules, invented names, look-alike pairs (change tool-choice, C6 and C7)."""

import json
import re
from collections import Counter, defaultdict

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from dndllm.config_util import ConfigError
from dndllm.fact_match import all_match
from dndllm.toolchat.config import load_config
from dndllm.toolchat.questions import QuestionsError, write_questions
from dndllm.toolchat.score import ENTITY_TOOLS
from dndllm.training.pairs import held_out_documents
from tests.test_toolchat_extra import RULES, _extra_world

SECOND = 83  # questions of the second set in the small world


def _held(root):
    rows = pq.read_table(root / "pairs.parquet").to_pylist()
    return held_out_documents(7, {r["doc_id"] for r in rows}, 0.1)


def _choice_world(root, *, rules=None, look_alikes=None, **changes):
    """The second set's world, and a third set that asks about the rules again."""
    path = _extra_world(root)
    held = _held(root)
    free = [f"phb24.spell.s{i}" for i in range(48) if f"phb24.spell.s{i}" not in held]
    items = [
        d for i in range(10) if (d := f"phb{'14' if i % 2 == 0 else '24'}.item.i{i}") not in held
    ]
    if rules is None:
        rules = [r | {"topic": f"new{i}", "ask": f"Again, rule {i}?"} for i, r in enumerate(RULES)]
    if look_alikes is None:
        look_alikes = [
            {
                "topic": f"pair{i}",
                "rule": {k: RULES[i][k] for k in ("doc", "facts")} | {"ask": f"How does {i} work?"},
                "thing": {"doc": free[i], "field": "level"},
            }
            for i in range(10)
        ]
    (root / "rules-2.yaml").write_text(yaml.safe_dump(rules))
    (root / "look-alikes.yaml").write_text(yaml.safe_dump(look_alikes))
    raw = dict(
        rules=str(root / "rules-2.yaml"),
        rule_tools=["ask_rules"],
        held_out_share=0.2,
        wordings=dict(shop=["Price of {name}?"], craft=["Worth {price} gp: craft {name}?"]),
        shop_items=items[:5],
        look_alikes=str(root / "look-alikes.yaml"),
        invented=dict(
            count=30,
            things=dict(
                beast=dict(fields=["ac", "cr"], patterns=["{first} {last}", "Old {first} Cat"],
                           first=[f"Zor{c}" for c in "abcdefgh"], last=["Maw", "Fang", "Eye"]),
                charm=dict(fields=["level"], patterns=["{first} {last}"],
                           first=[f"Quil{c}" for c in "abcdefgh"], last=["Veil", "Lamp"]),
            ),
        ),
    )  # fmt: skip
    raw = {k: v for k, v in {**raw, **changes}.items() if v is not None}
    (root / "choice.yaml").write_text(yaml.safe_dump(raw))
    config = yaml.safe_load(path.read_text())
    config["extra"] = [config["extra"], str(root / "choice.yaml")]
    config["wordings"]["level"] = ["Level of {name}?"]
    path.write_text(yaml.safe_dump(config, sort_keys=False))
    return path


def _cases(cfg):
    write_questions(cfg, say=lambda line: None)
    files = sorted(cfg.questions_dir.glob("batch-*.json"))
    return [json.loads(f.read_text()) for f in files]


@pytest.fixture
def third(tmp_path):
    def run(**changes):
        batches = _cases(load_config(_choice_world(tmp_path, **changes)))
        return [c for b in batches[4 + 9 :] for c in b]  # 83 questions are 9 batches of 10

    return run


def test_the_earlier_batches_stay_the_same(tmp_path):
    both = _choice_world(tmp_path)
    raw = yaml.safe_load(both.read_text())
    alone = tmp_path / "alone.yaml"
    changed = raw | {"extra": raw["extra"][0], "folder": str(tmp_path / "alone")}
    alone.write_text(yaml.safe_dump(changed, sort_keys=False))
    before, after = _cases(load_config(alone)), _cases(load_config(both))
    assert len(before) == 4 + 9 and after[: len(before)] == before
    everything = [c for b in after for c in b]
    assert len({c["id"] for c in everything}) == len({c["prompt"] for c in everything})
    assert len({c["id"] for c in everything}) == len(everything)


def test_every_kind_is_there_and_mixed_from_the_first_batch(third):
    cases = third()
    assert Counter(c["group"] for c in cases) == {"rules": 20, "made-up": 30, "choice": 30}
    assert {c["group"] for c in cases[:10]} == {"rules", "made-up", "choice"}


def test_one_in_five_of_each_kind_is_held_out(third):
    held = Counter(c["group"] for c in third() if c["set"] == "val")
    assert held["rules"] == 4 and 6 <= held["made-up"] <= 10 and 6 <= held["choice"] <= 7


def test_the_two_of_a_pair_are_in_the_same_set(third):
    sets, prompts = defaultdict(set), defaultdict(list)
    for case in (c for c in third() if c["group"] == "choice"):
        pair = case["id"].rsplit(".", 1)[0]
        sets[pair].add(case["set"])
        prompts[pair].append(case)
    assert len(sets) == 15 and all(len(s) == 1 for s in sets.values())
    assert all(len(p) == 2 for p in prompts.values())


def test_a_price_pair_asks_the_shop_and_the_calculator(third):
    cases = [c for c in third() if c["group"] == "choice"]
    for case in (c for c in cases if c["category"] == "crafting"):
        assert case["expectedTools"] == ["calculate_crafting"]
        shop = next(c for c in cases if c["id"] == case["id"].rsplit(".", 1)[0] + ".shop")
        assert shop["category"] == "value" and shop["expectedTools"] == list(ENTITY_TOOLS)
        price = shop["answerFacts"][0]["variants"][0]  # "3,000 gp"
        assert f"Worth {price}: craft" in case["prompt"]
        half = int(price.split(" ")[0].replace(",", "")) // 2
        assert case["answerFacts"][0]["variants"][0] == f"{half} gp"


def test_a_rule_pair_asks_for_the_rule_and_the_thing(third):
    cases = {c["id"]: c for c in third() if ".pair" in c["id"]}
    rule, thing = cases["tx.choice.pair3.rule"], cases["tx.choice.pair3.thing"]
    assert rule["category"] == "rules" and rule["expectedTools"] == ["ask_rules"]
    assert all_match([f["variants"] for f in rule["answerFacts"]], "DC 13")
    assert thing["category"] == "level" and thing["expectedTools"] == list(ENTITY_TOOLS)
    assert thing["evidence"][0].startswith("phb24.spell.") and thing["docId"] == ""


def test_invented_names_are_unique_and_share_no_word_across_the_sets(third):
    cases = [c for c in third() if c["group"] == "made-up"]
    words = defaultdict(set)
    for case in cases:
        word = next(w for w in case["prompt"].replace("?", "").split() if w[:3] in ("Zor", "Qui"))
        words[word].add(case["set"])
    assert all(len(sets) == 1 for sets in words.values())  # or the word itself gives it away
    assert {c["id"].rsplit(".", 1)[1] for c in cases} == {"ac", "cr", "level"}


def test_an_invented_name_that_exists_is_not_asked_about(third):
    things = dict(m=dict(fields=["ac"], patterns=["{first} {last}"], first=["Monster", "Zorn"],
                         last=["1", "2", "x"]))  # fmt: skip
    cases = third(invented=dict(count=4, things=things))
    prompts = " ".join(c["prompt"] for c in cases if c["group"] == "made-up")
    assert "Monster x" in prompts and "Monster 1" not in prompts and "Monster 2" not in prompts


def test_too_few_names_are_refused(third):
    things = dict(m=dict(fields=["ac"], patterns=["{first} {last}"], first=["Zorn"], last=["x"]))
    with pytest.raises(QuestionsError, match="invented"):
        third(invented=dict(count=4, things=things))


def test_a_topic_of_an_earlier_set_stays_in_its_set(tmp_path):
    rules = [r | {"ask": f"Again, rule {i}?"} for i, r in enumerate(RULES)]  # the same topics
    cases = [c for b in _cases(load_config(_choice_world(tmp_path, rules=rules))) for c in b]
    sets = defaultdict(set)
    for case in (c for c in cases if c.get("group") == "rules"):
        n = int(case["evidence"][0].rsplit(".r", 1)[1])
        sets[n // 2].add(case["set"])
    assert len(sets) == 10 and all(len(s) == 1 for s in sets.values())


def test_a_thing_named_like_a_held_out_one_is_refused(tmp_path):
    """The other edition's Longsword gives away the facts of the held-out one."""
    path = _choice_world(tmp_path)
    item = yaml.safe_load((tmp_path / "choice.yaml").read_text())["shop_items"][0]
    table = pq.read_table(tmp_path / "app/documents.parquet")
    docs = table.to_pylist()
    held = min(_held(tmp_path) & {d["id"] for d in docs})
    name = next(d["name"] for d in docs if d["id"] == item)
    docs = [d | {"name": name.upper()} if d["id"] == held else d for d in docs]
    pq.write_table(
        pa.Table.from_pylist(docs, schema=table.schema), tmp_path / "app/documents.parquet"
    )
    with pytest.raises(QuestionsError, match=f"{re.escape(item)} is held out"):
        _cases(load_config(path))


def test_a_thing_the_pairs_hold_out_is_refused(tmp_path):
    _extra_world(tmp_path)
    doc = sorted(d for d in _held(tmp_path) if ".spell." in d)[0]
    pair = {
        "topic": "p",
        "rule": {"doc": RULES[0]["doc"], "ask": "How?", "facts": [["DC 10"]]},
        "thing": {"doc": doc, "field": "level"},
    }
    with pytest.raises(QuestionsError, match=doc):
        _cases(load_config(_choice_world(tmp_path, look_alikes=[pair])))


@pytest.mark.parametrize(
    "change,name",
    [
        ({"wordings": {"shop": ["{name}?"]}}, "wordings"),
        ({"rule_tools": None}, "rule_tools"),
        ({"held_out_share": 2}, "held_out_share"),
        ({"invented": {"count": 3}}, "invented"),
        ({"shop_items": ["phb14.item.none"]}, "phb14.item.none"),
        ({"nonsense": 1}, "nonsense"),
    ],
)
def test_bad_settings_are_named(tmp_path, change, name):
    with pytest.raises((ConfigError, QuestionsError), match=name):
        _cases(load_config(_choice_world(tmp_path, **change)))

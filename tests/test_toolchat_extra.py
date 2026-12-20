"""The second set: rules, crafting, lists, more made-up names (tool-calls design B15)."""

import json
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
import yaml

from dndllm.config_util import ConfigError
from dndllm.fact_match import all_match
from dndllm.toolchat.config import load_config
from dndllm.toolchat.questions import QuestionsError, write_questions
from tests.toolchat_fixtures import world, write_world
from tests.training_fixtures import pair_row

RULES = [
    {"topic": f"t{i // 2}", "doc": f"phb14.rule.r{i}", "ask": f"What about rule {i}?",
     "facts": [[f"DC {i + 10}"]]}
    for i in range(20)
]


def _pair(doc, edition, field, expected):
    return pair_row(doc, f"{field} {doc}?", "x", edition=edition) | {
        "id": f"{doc}.t.{field}", "field": field, "expected": expected,
    }


def _doc(id, name, text="", holdout="train"):
    return {"id": id, "name": name, "text": text, "edition": "2014", "holdout": holdout}


def _extra_world(root, rules=RULES, quiz=(), **changes):
    """The small world plus spells, items and rule texts; returns the config's path."""
    docs, pairs = world()
    app = [_doc(d["id"], d["name"]) for d in docs if d["app"]]
    for i in range(48):
        doc = f"phb24.spell.s{i}"
        app.append(_doc(doc, f"Spell {i}"))
        level = [["cantrip"]] if i % 4 == 0 else [[f"level {i % 4}", f"{i % 4}th level"]]
        pairs += [
            _pair(doc, "2024", "level", level),
            _pair(doc, "2024", "classes", [["Wizard"], ["Bard" if i % 8 < 4 else "Cleric"]]),
        ]
    for i in range(40):
        pairs.append(_pair(f"mm14.monster.m{4 * i + 1}", "2014", "cr", [[str(i % 4 + 20)]]))
    for i, edition in enumerate(("2014", "2024") * 5):
        doc = f"phb{edition[2:]}.item.i{i}"
        app.append(_doc(doc, f"Item {i}"))
        pairs.append(_pair(doc, edition, "value", [[f"{i + 1},000 gp", f"{i + 1}000 gp"]]))
    for rule in RULES:
        n = int(rule["doc"].rsplit(".r", 1)[1]) + 10
        holdout = "quiz" if rule["doc"] in quiz else "train"
        app.append(_doc(rule["doc"], rule["doc"], f"Make a DC {n} check.", holdout))
    (root / "rules.yaml").write_text(yaml.safe_dump(rules))
    raw = dict(
        rules=str(root / "rules.yaml"),
        rule_tools=["ask_rules", "search_dnd"],
        wordings=dict(
            rarity=["Craft {rarity} thing?", "Make {rarity} thing?"],
            price=["Craft for {price} gp?"],
            item=["Craft {name}?"],
            spells=["Which {spells} for a {class}?"],
            monsters=["Which monsters of CR {cr}?"],
        ),
        prices=[50, 150, 1500, 2000],
        items=[f"phb{'14' if i % 2 == 0 else '24'}.item.i{i}" for i in range(10)],
        lists=9,
        made_up={"ac": [f"Unreal {i}" for i in range(20)]},
    )
    (root / "extra.yaml").write_text(yaml.safe_dump({**raw, **changes}))
    path = write_world(root, pairs=pairs, extra=str(root / "extra.yaml"))
    pq.write_table(pa.Table.from_pylist(app), root / "app/documents.parquet")
    return path


@pytest.fixture
def write(tmp_path):
    def run(**changes):
        cfg = load_config(_extra_world(tmp_path, **changes))
        write_questions(cfg, say=lambda line: None)
        files = sorted(cfg.questions_dir.glob("batch-*.json"))
        batches = [json.loads(f.read_text()) for f in files]
        return cfg, batches[:4], [c for b in batches[4:] for c in b]

    return run


def _of(cases, group):
    return [c for c in cases if c.get("group") == group]


def test_the_extra_batches_follow_and_the_first_ones_stay(tmp_path, write):
    _, first, extra = write()
    plain = tmp_path / "plain"
    pairs = pq.read_table(tmp_path / "pairs.parquet").to_pylist()
    cfg = load_config(write_world(plain, pairs=pairs))
    (plain / "app/documents.parquet").write_bytes((tmp_path / "app/documents.parquet").read_bytes())
    write_questions(cfg, say=lambda line: None)
    alone = [json.loads(f.read_text()) for f in sorted(cfg.questions_dir.glob("*.json"))]
    assert first == alone
    # 20 rules; 5 rarities × 2 editions × 2 wordings, 4 prices, 10 items; 9 lists; 20 made up
    assert Counter(c["group"] for c in extra) == {
        "rules": 20, "crafting": 34, "lists": 9, "made-up": 20,
    }
    everything = [c for b in first for c in b] + extra
    assert len({c["id"] for c in everything}) == len({c["prompt"] for c in everything})
    assert len({c["id"] for c in everything}) == 40 + 83


def test_the_lists_come_first(write):
    """So the first batch shows whether they work."""
    assert [c["group"] for c in write()[2]][:9] == ["lists"] * 9


def test_each_kind_needs_its_own_tool(write):
    cfg, _, extra = write()
    tools = {g: {tuple(c["expectedTools"]) for c in _of(extra, g)}
             for g in ("rules", "crafting", "lists", "made-up")}
    assert tools == {
        "rules": {("ask_rules", "search_dnd")},
        "crafting": {("calculate_crafting",)},
        "lists": {("list_entities",)},
        "made-up": {tuple(cfg.expected_tools)},
    }


def test_every_kind_has_held_out_questions(write):
    _, _, extra = write()
    held = Counter(c["group"] for c in extra if c["set"] == "val")
    assert held == {"rules": 2, "crafting": 3, "lists": 1, "made-up": 2}
    assert all(c["docId"] == "" for c in extra)  # in no hold-out of the pairs


def test_a_topic_is_held_out_as_a_whole_and_rarities_never(write):
    _, _, extra = write()
    by_topic = {}
    for case in _of(extra, "rules"):
        n = int(case["evidence"][0].rsplit(".r", 1)[1])
        by_topic.setdefault(n // 2, set()).add(case["set"])
    assert all(len(sets) == 1 for sets in by_topic.values())
    assert {c["set"] for c in _of(extra, "crafting") if "thing?" in c["prompt"]} == {"train"}


def _crafting(extra, part):
    return next(c for c in _of(extra, "crafting") if part(c["prompt"]))


@pytest.mark.parametrize(
    "year,good,bad",
    [
        ("2014", "25 workweeks and 20,000 gp", "125 days and 2,000 gp"),
        ("2024", "125 days and 20,000 gp", "25 workweeks and 20,000 gp"),
    ],
)
def test_crafting_a_magic_item_follows_the_edition(write, year, good, bad):
    _, _, extra = write()
    cases = [c for c in _of(extra, "crafting") if "a very rare" in c["prompt"]]
    case = next(c for c in cases if ("2024" in c["prompt"]) == (year == "2024"))
    facts = [f["variants"] for f in case["answerFacts"]]
    assert all_match(facts, good) and not all_match(facts, bad)
    assert any("an uncommon" in c["prompt"] for c in _of(extra, "crafting"))


def test_crafting_by_price_follows_the_edition(write):
    _, _, extra = write()
    for case in (c for c in _of(extra, "crafting") if "for 1500 gp" in c["prompt"]):
        facts = [f["variants"] for f in case["answerFacts"]]
        new = "2024" in case["prompt"]
        assert all_match(facts, "Materials: 750 gp; time: " + ("150 days" if new else "30 weeks"))
        assert not all_match(facts, "Materials: 750 gp; time: 15 days")
        assert case["toolDataFacts"] == [{"variants": ["750"]}]


def test_an_item_is_crafted_from_its_price(write):
    _, _, extra = write()
    case = _crafting(extra, lambda p: "Craft an item 2?" in p)  # 3,000 gp, 2014
    assert all_match([f["variants"] for f in case["answerFacts"]], "1,500 gp and 60 workweeks")
    assert case["evidence"] == ["phb14.item.i2"]


def test_a_list_needs_names_from_all_over_it(write):
    _, _, extra = write()
    lists = _of(extra, "lists")
    assert sum("monsters" in c["prompt"] for c in lists) == 3
    for case in lists:
        names = [v for f in case["answerFacts"] for v in f["variants"]]
        assert len(case["answerFacts"]) == 3 and len(names) == len(set(names)) >= 3
        assert all_match([f["variants"] for f in case["answerFacts"]], " / ".join(names))
        if "cantrips" in case["prompt"]:
            assert all(int(n.split()[1]) % 4 == 0 for n in names)


def test_a_fact_that_is_not_in_the_rule_text_is_refused(write):
    wrong = [RULES[0] | {"facts": [["DC 99"]]}, *RULES[1:]]
    with pytest.raises(QuestionsError, match=r"r0.*DC 99"):
        write(rules=wrong)


def test_a_rule_of_the_quiz_documents_is_refused(write):
    with pytest.raises(QuestionsError, match="r3"):
        write(quiz=["phb14.rule.r3"])


def test_an_existing_name_is_refused(write):
    with pytest.raises(QuestionsError, match="Spell 3"):
        write(made_up={"ac": ["Spell 3"]})


@pytest.mark.parametrize(
    "change,name",
    [
        ({"prices": [75]}, "prices"),
        ({"items": ["phb14.item.none"]}, "phb14.item.none"),
        ({"lists": 500}, "lists"),
    ],
)
def test_bad_settings_are_named_by_the_command(write, change, name):
    with pytest.raises((QuestionsError, ConfigError), match=name):
        write(**change)


def test_the_real_files_give_600_more_questions():
    from dndllm.toolchat.questions import make_batches

    root = Path(__file__).parents[1]
    cfg = load_config(root / "configs/toolchat/questions.yaml")
    if (root / "data/toolchat/rules.yaml").read_bytes().startswith(b"\0GITCRYPT"):
        pytest.skip("data is locked")
    batches = make_batches(cfg)
    assert [len(b) for b in batches] == [50] * 22


def test_a_question_that_holds_its_own_answer_is_refused(write):
    given = [RULES[0] | {"ask": "Is it a DC 10 check?"}, *RULES[1:]]
    with pytest.raises(QuestionsError, match=r"r0.*DC 10"):
        write(rules=given)


def test_an_answer_may_be_held_to_other_words_than_the_book(write):
    """The book text is scanned: it may say "Speed O" where the answer says 0."""
    _, _, extra = write(rules=[RULES[0] | {"answer": [["ten"]]}, *RULES[1:]])
    case = next(c for c in extra if c["evidence"] == ["phb14.rule.r0"])
    assert case["toolDataFacts"] == [{"variants": ["DC 10"]}]
    assert case["answerFacts"] == [{"variants": ["ten"]}]


def test_monsters_of_one_rating_are_held_out_in_both_editions(tmp_path):
    from dndllm.toolchat.questions import extra_writers

    [writer] = extra_writers(load_config(_extra_world(tmp_path)))
    writer.lists()
    holds = {writer.holds[id] for id in writer.holds if ".cr-" in id}
    assert holds and not any("2014" in h or "2024" in h for h in holds)

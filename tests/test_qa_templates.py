# cspell:ignore Tavren Iselle Velmoor Stonekin
import pytest

from dndllm.qa.templates import Fact, facts
from tests.qa_fixtures import GOAT_FIELDS


def _by_field(etype, fields):
    found, unparsed = facts(etype, fields)
    return {f.field: f for f in found}, unparsed


# ---- 2.1 Monster -----------------------------------------------------------------------------


def test_monster_fields():
    got, unparsed = _by_field("Monster", GOAT_FIELDS)
    assert unparsed == []
    assert got["cr"] == Fact("cr", "challenge rating", "1/4", (("1/4",),))
    assert got["ac"].value == "12" and got["ac"].evidence == (("12",),)
    assert got["hp"].value == "13 (2d8 + 4)"
    assert got["hp"].evidence == (("13",), ("2d8+4",))
    assert got["size"].value == "Medium"
    assert got["type"].value == "beast"
    assert got["alignment"].value == "unaligned"
    assert got["speed"].value == "40 feet, climb 30 feet"
    assert got["speed"].evidence == (("40",), ("30",))
    assert got["str"] == Fact("str", "Strength score", "14", (("14",),))
    assert got["cha"].value == "5"
    assert len(got) == 13


@pytest.mark.parametrize(
    ("field", "raw", "value"),
    [
        ("cr", {"cr": "2"}, "2"),
        ("ac", [{"ac": 17, "from": ["natural armor"]}], "17"),
        ("type", {"type": "giant", "tags": ["Bard"]}, "giant"),
        ("alignment", ["L", "G"], "lawful good"),
        ("alignment", ["N"], "neutral"),
        ("alignment", ["A"], "any alignment"),
        ("size", ["S", "M"], "Small or Medium"),
        (
            "speed",
            {"walk": 30, "fly": {"number": 60, "condition": "(hover)"}},
            "30 feet, fly 60 feet",
        ),
    ],
)
def test_monster_shapes(field, raw, value):
    got, _ = _by_field("Monster", {field: raw})
    assert got[field].value == value


@pytest.mark.parametrize(
    ("field", "raw"),
    [
        ("ac", [{"special": "14 + PB"}]),
        ("hp", {"special": "equal to five times your level"}),
        ("cr", {"cr": "", "coven": "8"}),
        ("alignment", ["L", "NX", "C", "E"]),
        ("alignment", [{"alignment": ["C", "E"], "chance": 50}, {"alignment": ["N"]}]),
        ("speed", {"walk": {"special": "?"}}),
    ],
)
def test_unknown_monster_shapes_are_unparsed(field, raw):
    got, unparsed = _by_field("Monster", {field: raw})
    assert field not in got and unparsed == [field]


def test_unsupported_fields_and_types_are_ignored():
    assert facts("Monster", {"action": [{"name": "Bite"}], "entries": ["x"]}) == ([], [])
    assert facts("Lore", {"category": "x"}) == ([], [])


# ---- 2.2 Spell -------------------------------------------------------------------------------


def test_spell_fields():
    from tests.qa_fixtures import FROST_FIELDS_2024

    got, unparsed = _by_field("Spell", FROST_FIELDS_2024)
    assert unparsed == []
    assert set(got) == {"level", "school", "time", "range", "components", "duration", "classes"}
    assert got["level"].value == "level 2"
    assert got["level"].evidence == (("level 2", "2nd level", "2nd-level"),)
    assert got["school"].value == "Evocation"
    assert got["time"].value == "1 action"
    assert got["time"].evidence == (("1 action", "action"),)
    assert got["range"].value == "60 feet"
    assert got["components"].value == "V, S, M (a chip of blue glass)"
    assert got["components"].evidence == (("V, S, M",), ("a chip of blue glass",))
    assert got["duration"].value == "Instantaneous"
    assert got["classes"].value == "Druid and Wizard"
    assert got["classes"].evidence == (("Druid",), ("Wizard",))


@pytest.mark.parametrize(
    ("field", "raw", "value"),
    [
        ("level", 0, "cantrip"),
        ("time", [{"number": 1, "unit": "bonus"}], "1 bonus action"),
        ("time", [{"number": 10, "unit": "minute"}], "10 minutes"),
        ("range", {"type": "point", "distance": {"type": "self"}}, "Self"),
        ("range", {"type": "point", "distance": {"type": "touch"}}, "Touch"),
        ("range", {"type": "point", "distance": {"type": "miles", "amount": 1}}, "1 mile"),
        ("components", {"v": True}, "V"),
        (
            "components",
            {"v": True, "m": {"text": "a pearl worth 100 gp"}},
            "V, M (a pearl worth 100 gp)",
        ),
        (
            "duration",
            [{"type": "timed", "duration": {"type": "minute", "amount": 1}, "concentration": True}],
            "Concentration, up to 1 minute",
        ),
        ("duration", [{"type": "timed", "duration": {"type": "hour", "amount": 8}}], "8 hours"),
        ("ritual", True, "yes"),
        ("concentration", True, "yes"),
    ],
)
def test_spell_shapes(field, raw, value):
    got, _ = _by_field("Spell", {field: raw})
    assert got[field].value == value


def test_spell_yes_no_facts_have_their_own_wording():
    got, _ = _by_field("Spell", {"ritual": True, "concentration": True})
    assert got["ritual"].evidence == (("ritual",),)
    assert "{name}" in got["ritual"].forms[0][0] and got["ritual"].forms
    assert got["concentration"].evidence == (("concentration",),)


@pytest.mark.parametrize(
    ("field", "raw"),
    [
        ("school", "Q"),
        ("range", {"type": "cone", "distance": {"type": "feet", "amount": 15}}),
        ("duration", [{"type": "permanent", "ends": ["dispel"]}]),
        ("time", [{"unit": "action", "condition": "1"}]),
    ],
)
def test_unknown_spell_shapes_are_unparsed(field, raw):
    got, unparsed = _by_field("Spell", {field: raw})
    assert field not in got and unparsed == [field]


def test_false_flags_make_no_fact():
    assert facts("Spell", {"ritual": False, "concentration": False}) == ([], [])


# ---- 2.3 other entity types ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("etype", "field", "raw", "value", "evidence"),
    [
        ("MagicItem", "rarity", "very rare", "very rare", (("very rare",),)),
        ("MagicItem", "reqAttune", True, "yes", (("attunement",),)),
        (
            "MagicItem",
            "reqAttune",
            "by a Spellcaster",
            "yes, by a Spellcaster",
            (("attunement by a Spellcaster",),),
        ),
        ("God", "pantheon", "Stonekin Circle", "Stonekin Circle", (("Stonekin Circle",),)),
        ("God", "domains", ["Knowledge", "War"], "Knowledge and War", (("Knowledge",), ("War",))),
        ("God", "alignment", ["L", "N"], "lawful neutral", (("lawful neutral", "LN"),)),
        ("God", "province", "god of storms", "god of storms", (("god of storms",),)),
        ("God", "symbol", "A silver anchor", "A silver anchor", (("A silver anchor",),)),
        ("Race", "size", ["M"], "Medium", (("Medium",),)),
        ("Race", "speed", 30, "30 feet", (("30",),)),
        ("Race", "darkvision", 60, "60 feet", (("60 feet", "60 ft"),)),
        ("Weapon", "dmg1", "1d10", "1d10", (("1d10",),)),
        ("Weapon", "dmgType", "P", "piercing", (("piercing",),)),
        ("Weapon", "weaponCategory", "martial", "martial", (("martial",),)),
        (
            "Weapon",
            "property",
            ["AF|DMG", "LD"],
            "ammunition and loading",
            (("ammunition",), ("loading",)),
        ),
        ("Weapon", "range", "30/90", "30/90 feet", (("30/90",),)),
        ("Weapon", "weight", 3, "3 lb.", (("3 lb", "3lb"),)),
        ("Armor", "ac", 11, "11", (("11",),)),
        ("Armor", "type", "MA", "medium armor", (("medium",),)),
        ("Armor", "stealth", True, "yes", (("stealth",),)),
        ("Armor", "strength", "13", "Strength 13", (("13",),)),
        ("Feat", "prerequisite", [{"level": 4}], "level 4", (("level 4", "4th level"),)),
        (
            "Feat",
            "prerequisite",
            [{"race": [{"name": "dwarf"}]}, {"race": [{"name": "gnome"}]}],
            "dwarf or gnome",
            (("dwarf",), ("gnome",)),
        ),
        ("Feat", "prerequisite", [{"ability": [{"str": 13}]}], "Strength 13", (("Strength 13",),)),
        (
            "Background",
            "skillProficiencies",
            [{"sleight of hand": True, "stealth": True}],
            "Sleight Of Hand and Stealth",
            (("Sleight Of Hand",), ("Stealth",)),
        ),
        ("Item", "value", 15000, "150 gp", (("150 gp",),)),
        ("Item", "value", 150000, "1,500 gp", (("1,500 gp", "1500 gp"),)),
        ("Item", "value", 5, "5 cp", (("5 cp",),)),
        ("Item", "weight", 0.5, "0.5 lb.", (("0.5 lb", "0.5lb"),)),
        ("Trap", "detectDc", 10, "DC 10", (("DC 10",),)),
        ("Trap", "disarmDc", 15, "DC 15", (("DC 15",),)),
    ],
)
def test_other_types(etype, field, raw, value, evidence):
    got, unparsed = _by_field(etype, {field: raw})
    assert unparsed == []
    assert got[field].value == value
    assert got[field].evidence == evidence


@pytest.mark.parametrize(
    ("etype", "field", "raw"),
    [
        ("MagicItem", "rarity", "none"),
        ("MagicItem", "rarity", "varies"),
        ("Weapon", "property", ["ZZ"]),
        ("Weapon", "dmgType", "Q"),
        ("Feat", "prerequisite", [{"psionics": True}]),
        ("Background", "skillProficiencies", [{"choose": {"from": ["arcana"]}}]),
        ("Armor", "type", "XA"),
    ],
)
def test_unknown_shapes_of_other_types_are_unparsed(etype, field, raw):
    got, unparsed = _by_field(etype, {field: raw})
    assert field not in got and unparsed == [field]


# ---- 2.4 wordings and pair making ------------------------------------------------------------


def _goat(fields=None):
    from tests.qa_fixtures import dnd_docs

    return dnd_docs()[0], GOAT_FIELDS if fields is None else fields


def test_every_monster_fact_in_the_text_becomes_a_pair():
    from dndllm.qa.templates import template_pairs

    doc, fields = _goat()
    pairs, stats = template_pairs(doc, fields, seed=7)
    assert len(pairs) == 13 and not stats
    ac = next(p for p in pairs if p["field"] == "ac")
    assert ac["id"] == "xphb.goat.t.ac"
    assert "Cave Goat" in ac["question"] and ac["question"].endswith("?")
    assert "Cave Goat" in ac["answer"] and "12" in ac["answer"] and ac["answer"].endswith(".")
    assert ac["quote"] == "" and ac["origin"] == "template" and ac["style"] == "stat"


def test_a_value_missing_from_the_text_is_dropped_and_counted():
    from dndllm.qa.templates import template_pairs

    doc, _ = _goat()
    pairs, stats = template_pairs(doc, {"ac": [99], "cr": "1/4", "hp": {"special": "x"}}, seed=7)
    assert [p["field"] for p in pairs] == ["cr"]
    assert stats == {"value not in text": 1, "unparsed field": 1}


def test_evidence_ignores_spacing_around_operators_and_case():
    from dndllm.qa.templates import template_pairs
    from tests.qa_fixtures import dnd_docs

    spell = dnd_docs()[1]  # 2024 wording: "Level 2 Evocation", "Casting Time: Action"
    from tests.qa_fixtures import FROST_FIELDS_2024

    pairs, stats = template_pairs(spell, FROST_FIELDS_2024, seed=7)
    assert {p["field"] for p in pairs} == {
        "level",
        "school",
        "time",
        "range",
        "components",
        "duration",
        "classes",
    }
    assert not stats


def test_wording_is_stable_and_varies_by_seed():
    from dndllm.qa.templates import template_pairs

    doc, fields = _goat()
    first, _ = template_pairs(doc, fields, seed=7)
    again, _ = template_pairs(doc, fields, seed=7)
    assert first == again
    other_seeds = [template_pairs(doc, fields, seed=s)[0] for s in range(1, 6)]
    assert any(o != first for o in other_seeds)


def test_special_wordings_fill_their_details():
    from dndllm.qa.templates import template_pairs

    doc = {
        **_goat()[0],
        "id": "x.item",
        "type": "MagicItem",
        "name": "Ring of Embers",
        "text": "Ring of Embers\nRing, rare (requires attunement by a Spellcaster)",
    }
    pairs, _ = template_pairs(doc, {"reqAttune": "by a Spellcaster", "rarity": "rare"}, seed=1)
    answers = {p["field"]: p["answer"] for p in pairs}
    assert answers["reqAttune"].endswith("by a Spellcaster.")
    assert "{" not in "".join(p["question"] + p["answer"] for p in pairs)


def test_articles_and_plural_labels_read_right():
    from dndllm.qa.templates import template_pairs

    doc, _ = _goat()
    answers = {
        p["answer"] for seed in range(20) for p in template_pairs(doc, {"int": 2}, seed=seed)[0]
    }
    assert "Cave Goat has an Intelligence score of 2." in answers
    assert not any(" a Intelligence" in a for a in answers)


# ---- expected facts (phase6 D2) ------------------------------------------------------------------


def test_every_template_answer_states_its_expected_facts():
    from dndllm.fact_match import all_match
    from dndllm.qa.templates import template_pairs
    from tests.qa_fixtures import FROST_FIELDS_2024, dnd_docs

    doc, fields = _goat()
    spell = dnd_docs()[1]
    pairs = (
        template_pairs(doc, fields, seed=7)[0] + template_pairs(spell, FROST_FIELDS_2024, seed=7)[0]
    )
    for pair in pairs:
        expected = pair["expected"]
        assert all_match(expected, pair["answer"]), pair
        assert not any(all_match([group], pair["question"]) for group in expected), pair
    ac = next(p for p in pairs if p["field"] == "ac")
    assert any("12" in group for group in ac["expected"])


def test_a_group_only_the_document_shows_is_not_expected():
    from dndllm.qa.templates import Fact, _expected

    fact = Fact("duration", "duration", "1 minute", (("1 minute",), ("concentration",)))
    assert _expected(fact, "How long does X last?", "X lasts 1 minute.") == [["1 minute"]]
    assert _expected(fact, "Does 1 minute X last?", "X lasts 1 minute.") == []


def test_short_codes_are_not_expected_they_match_inside_any_answer():
    from dndllm.fact_match import all_match
    from dndllm.qa.templates import Fact, _expected

    fact = Fact("alignment", "alignment", "lawful evil", (("lawful evil", "LE"),))
    expected = _expected(fact, "What is the alignment of X?", "X is lawful evil.")
    assert expected == [["lawful evil"]]
    assert not all_match(expected, "X has an alignment of neutral evil.")
    only_code = Fact("components", "components", "V", (("V",),))
    assert _expected(only_code, "What components does X need?", "X needs the components V.") == []
    number = Fact("cr", "challenge rating", "2", (("2",),))
    assert _expected(number, "What is the CR of X?", "X has a challenge rating of 2.") == [["2"]]

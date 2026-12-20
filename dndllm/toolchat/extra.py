"""More sets of questions: the app's other tools, made-up names (tool-calls design B15), and
look-alikes that need different tools (tool-choice design C6).

Rules questions are our own, each fact checked against the rule text. Crafting answers are worked
out from the published rules, lists from the facts of our pairs. Each kind names the tool that
must be used. A case's `group` says which kind it is, its `category` what it asks for; `docId` is
empty: no question here belongs to the documents instruction tuning holds out.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, fields
from itertools import chain, cycle, zip_longest
from pathlib import Path

from dndllm.config_util import ConfigError, check_keys, fraction, load_yaml, whole
from dndllm.fact_match import all_match
from dndllm.toolchat.score import ENTITY_TOOLS, FITTING

GOLD = re.compile(r"([\d,]+) gp")
# workweeks (Xanathar's Guide) and days (2024 Dungeon Master's Guide) and gold pieces
MAGIC = {
    "common": (1, 5, 50),
    "uncommon": (2, 10, 200),
    "rare": (10, 50, 2000),
    "very rare": (25, 125, 20000),
    "legendary": (50, 250, 100000),
}
# the setting that asks for a kind of question → its wordings and what each must hold
WORDINGS = {
    "prices": {"rarity": ("{rarity}",), "price": ("{price}",)},
    "items": {"item": ("{name}",)},
    "lists": {"spells": ("{spells}", "{class}"), "monsters": ("{cr}",)},
    "shop_items": {"shop": ("{name}",), "craft": ("{name}", "{price}")},
}
LIST_PARTS = 3  # an answer must hold a name from each of so many parts of the list
LIST_MOST = 20  # names; a longer list is cut off by the tool or the answer


class ExtraError(RuntimeError):
    """The extra questions cannot be written; the message says why."""


@dataclass(frozen=True)
class Things:
    """One sort of thing to invent names for."""

    fields: tuple[str, ...]  # the facts asked about
    patterns: tuple[str, ...]  # "{first} {last}", "Adult {first} Dragon"
    first: tuple[str, ...]
    last: tuple[str, ...]


@dataclass(frozen=True)
class ExtraConfig:
    """One more set of questions; a kind that is not set is not asked."""

    wordings: dict[str, tuple[str, ...]]
    held_out_share: float | None = None  # None: as the first set
    rules: Path | None = None
    rule_tools: tuple[str, ...] = ()
    prices: tuple[int, ...] = ()
    items: tuple[str, ...] = ()
    lists: int = 0
    made_up: dict[str, tuple[str, ...]] = field(default_factory=dict)
    invented: int = 0  # made-up names put together from `things`
    things: tuple[Things, ...] = ()
    shop_items: tuple[str, ...] = ()
    look_alikes: Path | None = None

    @property
    def made_up_fields(self) -> set[str]:
        return {*self.made_up, *(f for things in self.things for f in things.fields)}


def load_extra(path: Path, texts: Callable, kinds: Callable) -> ExtraConfig:
    """`texts` and `kinds`: the list readers of `dndllm.toolchat.config`."""
    raw = load_yaml(path)
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: expected a mapping")
    check_keys(raw, {f.name for f in fields(ExtraConfig)} - {"things"}, str(path))
    needed = {k: h for name, some in WORDINGS.items() if name in raw for k, h in some.items()}
    wordings = kinds(raw, "wordings") if needed or "wordings" in raw else {}
    if set(wordings) != set(needed):
        raise ConfigError(f"{path}: wordings must be for {', '.join(needed) or 'nothing'}")
    for kind, holds in needed.items():
        texts(list(wordings[kind]), f"wordings.{kind}", holds)
    prices = raw.get("prices", [])
    if not isinstance(prices, list) or not all(
        isinstance(p, int) and p > 0 and p % 50 == 0 for p in prices
    ):
        raise ConfigError(f"{path}: prices must be multiples of 50, got {prices!r}")
    files = {name: Path(raw[name]) for name in ("rules", "look_alikes") if name in raw}
    lists = {name: texts(raw[name], name) for name in ("items", "shop_items") if name in raw}
    return ExtraConfig(
        wordings=wordings,
        held_out_share=fraction(raw, "held_out_share") if "held_out_share" in raw else None,
        rule_tools=texts(raw.get("rule_tools"), "rule_tools") if files else (),
        prices=tuple(prices),
        lists=whole(raw, "lists", 1) if "lists" in raw else 0,
        made_up=kinds(raw, "made_up") if "made_up" in raw else {},
        **files,
        **lists,
        **(_invented(raw["invented"], texts) if "invented" in raw else {}),
    )


def _invented(raw: dict, texts: Callable) -> dict:
    if not isinstance(raw, dict) or not isinstance(raw.get("things"), dict) or not raw["things"]:
        raise ConfigError(f"invented must have a count and things, got {raw!r}")
    check_keys(raw, {"count", "things"}, "invented")
    parts = [f.name for f in fields(Things)]
    return {
        "invented": whole(raw, "count", 1),
        "things": tuple(
            Things(**{part: texts(things.get(part), f"invented.{name}.{part}") for part in parts})
            for name, things in raw["things"].items()
        ),
    }


def _slug(*parts: object) -> str:
    return re.sub(r"[^a-z0-9]+", "-", " ".join(map(str, parts)).lower()).strip("-")


def _a(thing: str) -> str:
    return f"{'an' if thing[0] in 'aeiou' else 'a'} {thing}"


def _number(count: int, *units: str) -> list[str]:
    return [f"{count}{dash}{unit}" for unit in units for dash in (" ", "-")]


def _time(year: str, weeks: int, days: int) -> list[str]:
    """How an answer may say the crafting time. Only the 2014 rules count in workweeks."""
    said = _number(days, "day")
    return said if year == "2024" else said + _number(weeks, "workweek", "week", "work-week")


def _craft(year: str, price: int) -> tuple[int, list[str]]:
    """Gold and time to craft something nonmagical of this price; a workweek is five days."""
    return price // 2, _time(year, price // 50, price // 10)


class ExtraWriter:
    """Words the extra questions with the writer of the first set, so no prompt comes twice."""

    def __init__(
        self, writer, extra: ExtraConfig, docs: dict[str, dict], rows: list[dict], held: set[str]
    ):
        self.writer, self.extra, self.docs, self.rows = writer, extra, docs, rows
        self.facts = {(r["doc_id"], r["field"]): r for r in rows if r["expected"]}
        self.held = held  # documents the pairs hold out
        # nor the same thing in another book: its facts are the held-out ones
        self.held_names = {writer.names[doc].lower() for doc in held if doc in writer.names}
        self.holds: dict[str, str] = {}  # case id → what is held out together; "" never is

    def _case(
        self,
        group: str,
        id: str,
        prompt: str,
        tools: Iterable[str],
        answer: list[list[str]],
        *,
        tool: list[list[str]] | None,
        evidence: Iterable[str] = (),
        hold: str | None = None,
        asks: str | None = None,
    ) -> dict:
        case = self.writer.case(
            f"tx.{group}.{id}",
            asks or group,
            prompt,
            expectedTools=list(tools),
            toolDataFacts=tool and [{"variants": v} for v in tool],
            answerFacts=[{"variants": v} for v in answer],
            evidence=list(evidence),
            set="train",
            docId="",
            group=group,
        )
        self.holds[case["id"]] = id if hold is None else hold
        return case

    def _ask(self, question: str, edition: str) -> str:
        prompt = self.writer.named(question, edition)
        if prompt in self.writer.prompts:
            raise ExtraError(f"asked twice: {prompt}")
        self.writer.prompts.add(prompt)
        return prompt

    def _rule(self, rule: dict, group: str, id: str, hold: str) -> dict:
        doc = self.docs.get(rule["doc"])
        if doc is None or doc["holdout"] != "train":
            raise ExtraError(f"{rule['doc']} is in no document we may train on")
        facts, said = (
            [[str(v) for v in fact] for fact in rule.get(key, rule["facts"])]
            for key in ("facts", "answer")
        )
        if wrong := [f for f in facts if not all_match([f], doc["text"])]:
            raise ExtraError(f"{rule['doc']} does not say {wrong[0]}")
        if given := [f for f in said if all_match([f], rule["ask"])]:
            raise ExtraError(f"{rule['doc']}: the question already says {given[0]}")
        return self._case(
            group, id, self._ask(rule["ask"], doc["edition"]), self.extra.rule_tools, said,
            tool=facts, evidence=[rule["doc"]], hold=hold, asks="rules",
        )  # fmt: skip

    def rules(self) -> list[dict]:
        rules = load_yaml(self.extra.rules) if self.extra.rules else []
        return [self._rule(r, "rules", self._rule_id(r["doc"]), r["topic"]) for r in rules]

    def _rule_id(self, doc: str) -> str:
        """The document; a later question about the same one gets a number."""
        count = self.writer.asked_rules[doc] = self.writer.asked_rules.get(doc, 0) + 1
        return doc if count == 1 else f"{doc}.{count}"

    def _crafting(
        self, group: str, id: str, question: str, year: str, gold: int, time: list[str], **more
    ) -> dict:
        return self._case(
            group, id, self._ask(question, year), FITTING["crafting"],
            [_number(gold, "gp", "gold"), time], tool=[[str(gold)]], asks="crafting", **more,
        )  # fmt: skip

    def crafting(self) -> list[dict]:
        out = []

        def add(id, question, year, gold, time, **more):
            out.append(self._crafting("crafting", id, question, year, gold, time, **more))

        for rarity, (weeks, days, gold) in MAGIC.items() if self.extra.prices else ():
            for year in ("2014", "2024"):
                time = _time(year, weeks, weeks * 5 if year == "2014" else days)
                for i, wording in enumerate(self.extra.wordings["rarity"]):
                    question = wording.replace("{rarity}", _a(rarity))
                    add(_slug(rarity, year, i), question, year, gold, time, hold="")
        for i, price in enumerate(self.extra.prices):
            year = ("2014", "2024")[i % 2]
            wording = self.writer.one_of(self.extra.wordings["price"])
            question = wording.replace("{price}", str(price))
            add(_slug(price, year), question, year, *_craft(year, price))
        for doc in self.extra.items:
            _, year, price = self._price(doc)
            name = self.docs[doc]["name"]
            wording = self.writer.one_of(self.extra.wordings["item"])
            question = wording.replace("{name}", _a(name.lower()))
            add(doc, question, year, *_craft(year, price), evidence=[doc], hold=_slug(name))
        return out

    def _price(self, doc: str) -> tuple[list[str], str, int]:
        """(ways to say it, edition, gold pieces) of an item."""
        row = self.facts.get((doc, "value"))
        said = list(row["expected"][0]) if row else []
        price = GOLD.fullmatch(said[0]) if said else None
        if doc not in self.docs or price is None:
            raise ExtraError(f"items: no price in gold pieces for {doc}")
        return said, row["edition"], int(price[1].replace(",", ""))

    def _trainable(self, doc: str) -> None:
        if doc in self.held or self.docs[doc]["name"].lower() in self.held_names:
            raise ExtraError(f"{doc} is held out with the pairs: ask about another one")

    def shop_pairs(self) -> list[dict]:
        """What an item costs in a shop, and what crafting it costs."""
        out = []
        for doc in self.extra.shop_items:
            said, year, price = self._price(doc)
            self._trainable(doc)
            if price % 50:
                raise ExtraError(f"shop_items: the price of {doc} is no multiple of 50")
            name = self.docs[doc]["name"].lower()
            shop, craft = (
                self.writer.one_of(self.extra.wordings[kind])
                .replace("{name}", _a(name))
                .replace("{price}", f"{price:,}")
                for kind in ("shop", "craft")
            )
            more = dict(evidence=[doc], hold=_slug(self.docs[doc]["name"]))
            out += [
                self._case("choice", f"{doc}.shop", self._ask(shop, year), ENTITY_TOOLS, [said],
                           tool=[said], asks="value", **more),
                self._crafting("choice", f"{doc}.craft", craft, year, *_craft(year, price), **more),
            ]  # fmt: skip
        return out

    def look_alikes(self) -> list[dict]:
        """A rule, and a thing with a like name."""
        out = []
        for pair in load_yaml(self.extra.look_alikes) if self.extra.look_alikes else ():
            topic, doc, asks = pair["topic"], pair["thing"]["doc"], pair["thing"]["field"]
            row, wordings = self.facts.get((doc, asks)), self.writer.cfg.wordings.get(asks)
            if row is None or not wordings or doc not in self.docs:
                raise ExtraError(f"look_alikes: no {asks} of {doc} to ask about")
            self._trainable(doc)
            facts = [list(fact) for fact in row["expected"]]
            question = self.writer.one_of(wordings).replace("{name}", self.docs[doc]["name"])
            prompt = self._ask(question, row["edition"])
            out += [
                self._rule(pair["rule"], "choice", f"{topic}.rule", topic),
                self._case("choice", f"{topic}.thing", prompt, ENTITY_TOOLS, facts, tool=facts,
                           evidence=[doc], hold=topic, asks=asks),
            ]  # fmt: skip
        return out

    def _lists(self) -> tuple[list[tuple], list[tuple]]:
        """Every list of a good length, spells and monsters: (id, question, edition, names, what
        it is held out with)."""
        facts = defaultdict(dict)
        for row in self.rows:
            wanted = row["field"] in ("level", "classes", "cr") and row["expected"]
            if wanted and row["doc_id"] in self.docs:
                first = [fact[0] for fact in row["expected"]]
                facts[row["doc_id"]][row["field"]] = (row["edition"], first)
        spells, monsters = defaultdict(set), defaultdict(set)
        for doc, known in facts.items():
            name = self.docs[doc]["name"]
            if {"level", "classes"} <= known.keys() and known["level"][0] == "2024":
                for who in known["classes"][1]:
                    spells[who, known["level"][1][0]].add(name)
            if "cr" in known and known["cr"][0] in ("2014", "2024"):
                monsters[known["cr"][0], known["cr"][1][0]].add(name)
        out: tuple[list, list] = ([], [])
        for (who, level), names in sorted(spells.items()):
            what = "cantrips" if level == "cantrip" else f"{level} spells"
            wording = self.writer.one_of(self.extra.wordings["spells"])
            question = wording.replace("{spells}", what).replace("{class}", who)
            id = _slug(who, level)
            out[0].append((id, question, "2024", names, id))
        for (year, cr), names in sorted(monsters.items()):
            wording = self.writer.one_of(self.extra.wordings["monsters"])
            question = wording.replace("{cr}", cr)
            rating = _slug("cr", cr.replace("/", " of "))
            out[1].append((f"{rating}-{year}", question, year, names, rating))
        return tuple([x for x in some if LIST_PARTS <= len(x[3]) <= LIST_MOST] for some in out)

    def lists(self) -> list[dict]:
        if not self.extra.lists:
            return []
        spells, monsters = self._lists()
        n_monsters = self.extra.lists // 3
        out = []
        for some, count in ((spells, self.extra.lists - n_monsters), (monsters, n_monsters)):
            if len(some) < count:
                raise ExtraError(f"lists: only {len(some)} of {count} can be asked")
            for i in self.writer.rng.permutation(len(some))[:count]:
                id, question, year, names, hold = some[int(i)]
                parts = [sorted(names)[k::LIST_PARTS] for k in range(LIST_PARTS)]
                prompt = self._ask(question, year)
                tools = FITTING["lists"]
                out.append(self._case("lists", id, prompt, tools, parts, tool=parts, hold=hold))
        return out

    def made_up(self) -> list[dict]:
        count = sum(map(len, self.extra.made_up.values()))
        cases = self.writer.made_up(count, self.extra.made_up)
        return [self._made_up(case, case["id"]) for case in cases] + self.invented()

    def _made_up(self, case: dict, hold: str) -> dict:
        self.holds[case["id"]] = hold
        return case | {"group": "made-up"}

    def invented(self) -> list[dict]:
        """Names put together from parts, the sorts of things and their facts in turn."""
        rng, exists = self.writer.rng, {name.lower() for name in self.writer.names.values()}
        queues = []
        for things in self.extra.things:
            names = {
                pattern.replace("{first}", first).replace("{last}", last): first
                for pattern in things.patterns
                for first in things.first
                for last in things.last
            }
            names = [(n, first) for n, first in names.items() if n.lower() not in exists]
            order = [names[int(i)] for i in rng.permutation(len(names))]
            queues.append(zip(cycle(things.fields), order))
        turns = [t for t in chain.from_iterable(zip_longest(*queues)) if t is not None]
        chosen = turns[: self.extra.invented]
        if len(chosen) < self.extra.invented:
            raise ExtraError(f"invented: only {len(chosen)} of {self.extra.invented} names")
        out = []
        for asks, (name, first) in chosen:
            [case] = self.writer.made_up(1, {asks: (name,)})
            # held out by the invented word: seen in training, it would give the answer away
            out.append(self._made_up(case, _slug(first)))
        return out

    def hold_out(self, cases: list[dict], share: float) -> list[dict]:
        """Mark about `share` of one kind's questions held out, whole topics at a time. A topic
        an earlier set asked about stays where it was."""
        count = round(share * len(cases))
        sizes = Counter(self.holds[c["id"]] for c in cases)
        before = self.writer.topics
        keys = sorted(k for k in sizes if k and k not in before)
        held = {k for k in sizes if before.get(k) == "val"}
        for i in self.writer.rng.permutation(len(keys)):
            if sum(sizes[k] for k in held) >= count:
                break
            held.add(keys[int(i)])
        for case in cases:
            case["set"] = "val" if self.holds[case["id"]] in held else "train"
        before |= {k: "val" if k in held else "train" for k in sizes if k}
        return cases

    def batches(self, size: int, share: float) -> list[list[dict]]:
        """The lists first: their batch shows whether the app can answer them."""
        share = self.extra.held_out_share or share
        lists = self.hold_out(self.lists(), share)
        pairs = self.shop_pairs() + self.look_alikes()
        kinds = (self.rules(), self.crafting(), self.made_up(), pairs)
        rest = list(chain.from_iterable(self.hold_out(kind, share) for kind in kinds))
        cases = lists + [rest[int(i)] for i in self.writer.rng.permutation(len(rest))]
        return [cases[i : i + size] for i in range(0, len(cases), size)]

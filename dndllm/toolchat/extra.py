"""The second set of questions: the app's other tools, and more made-up names (design B15).

Rules questions are our own, each fact checked against the rule text. Crafting answers are worked
out from the published rules, lists from the facts of our pairs. Each kind names the tool that
must be used. A case's `group` says which kind it is; `docId` is empty: no question here belongs
to the documents instruction tuning holds out.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, fields
from itertools import chain
from pathlib import Path

from dndllm.config_util import ConfigError, check_keys, load_yaml, whole
from dndllm.fact_match import all_match

GOLD = re.compile(r"([\d,]+) gp")
# workweeks (Xanathar's Guide) and days (2024 Dungeon Master's Guide) and gold pieces
MAGIC = {
    "common": (1, 5, 50),
    "uncommon": (2, 10, 200),
    "rare": (10, 50, 2000),
    "very rare": (25, 125, 20000),
    "legendary": (50, 250, 100000),
}
WORDINGS = {
    "rarity": ("{rarity}",),
    "price": ("{price}",),
    "item": ("{name}",),
    "spells": ("{spells}", "{class}"),
    "monsters": ("{cr}",),
}
LIST_PARTS = 3  # an answer must hold a name from each of so many parts of the list
LIST_MOST = 20  # names; a longer list is cut off by the tool or the answer


class ExtraError(RuntimeError):
    """The extra questions cannot be written; the message says why."""


@dataclass(frozen=True)
class ExtraConfig:
    rules: Path
    rule_tools: tuple[str, ...]
    wordings: dict[str, tuple[str, ...]]
    prices: tuple[int, ...]
    items: tuple[str, ...]
    lists: int
    made_up: dict[str, tuple[str, ...]]


def load_extra(path: Path, texts: Callable, kinds: Callable) -> ExtraConfig:
    """`texts` and `kinds`: the list readers of `dndllm.toolchat.config`."""
    raw = load_yaml(path)
    if not isinstance(raw, dict):
        raise ConfigError(f"{path}: expected a mapping")
    check_keys(raw, {f.name for f in fields(ExtraConfig)}, str(path))
    wordings = kinds(raw, "wordings")
    if set(wordings) != set(WORDINGS):
        raise ConfigError(f"{path}: wordings must be for {', '.join(WORDINGS)}")
    for kind, holds in WORDINGS.items():
        texts(list(wordings[kind]), f"wordings.{kind}", holds)
    prices = raw["prices"]
    if not isinstance(prices, list) or not all(
        isinstance(p, int) and p > 0 and p % 50 == 0 for p in prices
    ):
        raise ConfigError(f"{path}: prices must be multiples of 50, got {prices!r}")
    return ExtraConfig(
        rules=Path(raw["rules"]),
        rule_tools=texts(raw["rule_tools"], "rule_tools"),
        wordings=wordings,
        prices=tuple(prices),
        items=texts(raw["items"], "items"),
        lists=whole(raw, "lists", 1),
        made_up=kinds(raw, "made_up"),
    )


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


class ExtraWriter:
    """Words the extra questions with the writer of the first set, so no prompt comes twice."""

    def __init__(self, writer, extra: ExtraConfig, docs: dict[str, dict], rows: list[dict]):
        self.writer, self.extra, self.docs, self.rows = writer, extra, docs, rows
        self.holds: dict[str, str] = {}  # case id → what is held out together; "" never is

    def _case(
        self, group: str, id: str, prompt: str, tools: Iterable[str], answer: list[list[str]],
        *, tool: list[list[str]] | None, evidence: Iterable[str] = (), hold: str | None = None,
    ) -> dict:
        case = self.writer.case(
            f"tx.{group}.{id}",
            group,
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

    def rules(self) -> list[dict]:
        out = []
        for rule in load_yaml(self.extra.rules):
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
            out.append(
                self._case(
                    "rules", rule["doc"], self._ask(rule["ask"], doc["edition"]),
                    self.extra.rule_tools, said, tool=facts, evidence=[rule["doc"]],
                    hold=rule["topic"],
                )
            )
        return out

    def crafting(self) -> list[dict]:
        out = []

        def add(id, question, year, gold, time, **more):
            answer = [_number(gold, "gp", "gold"), time]
            more["tool"] = [[str(gold)]]
            prompt = self._ask(question, year)
            out.append(self._case("crafting", id, prompt, ["calculate_crafting"], answer, **more))

        def craft(id, question, year, price, **more):
            time = _time(year, price // 50, price // 10)  # a workweek is five days
            add(id, question, year, price // 2, time, **more)

        for rarity, (weeks, days, gold) in MAGIC.items():
            for year in ("2014", "2024"):
                time = _time(year, weeks, weeks * 5 if year == "2014" else days)
                for i, wording in enumerate(self.extra.wordings["rarity"]):
                    question = wording.replace("{rarity}", _a(rarity))
                    add(_slug(rarity, year, i), question, year, gold, time, hold="")
        for i, price in enumerate(self.extra.prices):
            year = ("2014", "2024")[i % 2]
            wording = self.writer.one_of(self.extra.wordings["price"])
            craft(_slug(price, year), wording.replace("{price}", str(price)), year, price)
        values = {
            r["doc_id"]: (r["expected"][0][0], r["edition"])
            for r in self.rows
            if r["field"] == "value"
        }
        for doc in self.extra.items:
            value, year = values.get(doc, ("", ""))
            price = GOLD.fullmatch(value)
            if doc not in self.docs or price is None:
                raise ExtraError(f"items: no price in gold pieces for {doc}")
            name = self.docs[doc]["name"]
            wording = self.writer.one_of(self.extra.wordings["item"])
            craft(
                doc, wording.replace("{name}", _a(name.lower())), year,
                int(price[1].replace(",", "")), evidence=[doc], hold=_slug(name),
            )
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
                tools = ["list_entities"]
                out.append(self._case("lists", id, prompt, tools, parts, tool=parts, hold=hold))
        return out

    def made_up(self) -> list[dict]:
        count = sum(map(len, self.extra.made_up.values()))
        cases = self.writer.made_up(count, self.extra.made_up)
        for case in cases:
            case["group"] = "made-up"
            self.holds[case["id"]] = case["id"]
        return cases

    def hold_out(self, cases: list[dict], share: float) -> list[dict]:
        """Mark about `share` of one kind's questions held out, whole topics at a time."""
        count = round(share * len(cases))
        sizes = Counter(self.holds[c["id"]] for c in cases)
        keys = sorted(k for k in sizes if k)
        held: set[str] = set()
        for i in self.writer.rng.permutation(len(keys)):
            if sum(sizes[k] for k in held) >= count:
                break
            held.add(keys[int(i)])
        for case in cases:
            case["set"] = "val" if self.holds[case["id"]] in held else "train"
        return cases

    def batches(self, size: int, share: float) -> list[list[dict]]:
        """The lists first: their batch shows whether the app can answer them."""
        lists = self.hold_out(self.lists(), share)
        kinds = (self.rules(), self.crafting(), self.made_up())
        rest = list(chain.from_iterable(self.hold_out(kind, share) for kind in kinds))
        cases = lists + [rest[int(i)] for i in self.writer.rng.permutation(len(rest))]
        return [cases[i : i + size] for i in range(0, len(cases), size)]

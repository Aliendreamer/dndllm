"""Validation and quiz hold-out sets: stratified, seeded, append-only (design D5).

- Stratum: (book, type); a book has one edition, so edition is covered too.
- Per book, the set sizes are `round(n × fraction)` over the entities not assigned yet, split
  over types by largest remainder.
- Within a type, entities are ranked by sha256(seed:id): a fixed order, independent of file order.
- Every entity is recorded (train too). Recorded assignments never change; new entities are
  assigned by the same rule.
"""

from __future__ import annotations

import hashlib
import math
from collections import defaultdict

TRAIN, VAL, QUIZ = "train", "val", "quiz"


def largest_remainder(total: int, counts: dict[str, int]) -> dict[str, int]:
    """Split `total` over the keys in proportion to `counts`; ties go to the larger, then by key."""
    n = sum(counts.values())
    if not n or not total:
        return dict.fromkeys(counts, 0)
    quotas = {k: total * c / n for k, c in counts.items()}
    share = {k: math.floor(q) for k, q in quotas.items()}
    left = total - sum(share.values())
    for k in sorted(counts, key=lambda k: (-(quotas[k] - share[k]), -counts[k], k))[:left]:
        share[k] += 1
    return share


def _rank(seed: int, entity_id: str) -> str:
    return hashlib.sha256(f"{seed}:{entity_id}".encode()).hexdigest()


def _pick(docs: list[dict], size: int, seed: int) -> list[str]:
    """`size` ids from `docs`, spread over types, lowest seeded rank first within each type."""
    by_type: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        by_type[d["type"]].append(d)
    split = largest_remainder(size, {t: len(ds) for t, ds in by_type.items()})
    picked = []
    for etype, ds in by_type.items():
        ranked = sorted(ds, key=lambda d: _rank(seed, d["id"]))
        picked += [d["id"] for d in ranked[: split[etype]]]
    return picked


def assign(
    docs: list[dict], existing: dict[str, str], seed: int, val_fraction: float, quiz_fraction: float
) -> tuple[dict[str, str], list[str]]:
    """(all assignments: old ones unchanged plus new ones, ids assigned before but now missing)."""
    assignments = dict(existing)
    by_book: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        if d["id"] not in existing:
            by_book[d["book"]].append(d)
    for new in by_book.values():
        for entity_id in _pick(new, round(len(new) * val_fraction), seed):
            assignments[entity_id] = VAL
        eligible = [d for d in new if d["id"] not in assignments and not d["checks_failed"]]
        size = min(round(len(new) * quiz_fraction), len(eligible))
        for entity_id in _pick(eligible, size, seed):
            assignments[entity_id] = QUIZ
        for d in new:  # every entity is recorded, so a rebuild never re-draws it
            assignments.setdefault(d["id"], TRAIN)
    present = {d["id"] for d in docs}
    missing = sorted(i for i in existing if i not in present)
    return dict(sorted(assignments.items())), missing

"""Stage 1 (design D1): page records → lines in reading order, with icon slots, minus furniture.

- Lines follow the PDF's stream order, which keeps columns apart (design D3).
- Each game icon becomes a slot where it sits: its shape signature, and its token when an
  accessibility label names it (design D4). Unlabelled slots get their token in stage 2, from a
  catalog learned over every book's labelled icons.
- Stat values drawn as labelled graphics become lines of their own (design D5).
- Dingbat placeholders, watermark fonts, drop caps and page-edge repeats are removed (design D6).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field

from dndllm.cosmere.records import Box, Char, Page, Shape

ICON_LABELS = {
    "action": "1 action",
    "one action": "1 action",
    "two actions": "2 actions",
    "three actions": "3 actions",
    "free action": "free action",
    "reaction": "reaction",
    "always active": "always active",
    "special activation": "special activation",
    "opportunity": "opportunity",
    "complication": "complication",
    "consequence": "consequence",
}
METALS = frozenset(
    [
        "iron",
        "steel",
        "tin",
        "pewter",
        "zinc",
        "brass",
        "copper",
        "bronze",
        "gold",
        "electrum",
        "cadmium",
        "bendalloy",
        "chromium",
        "nicrosil",
        "aluminum",
        "duralumin",
        "atium",
        "malatium",
        "lerasium",
        "harmonium",
    ]
)
# Stat values drawn as labelled badges: "Strength 2. Physical Defense 1". Sections protect the
# same lines from joining, so both stages build their pattern from this one.
STAT_LINE = (
    r"(?:Strength|Speed|Intellect|Willpower|Awareness|Presence"
    r"|(?:Physical|Cognitive|Spiritual)\ Defense)\ \d"
)
_STAT_LABEL = re.compile(f"^{STAT_LINE}", re.I | re.X)
_SPACES = re.compile(r" {2,}")
_SPACE_BEFORE_STOP = re.compile(r"(?<=\S) ([.,;:!?])(?=\s|$)")  # "Skate . You" (a font change)
_DIGITS = re.compile(r"\d+")

Signature = tuple[tuple[int, ...], float]


@dataclass(frozen=True)
class ExtractRules:
    watermark_fonts: tuple[str, ...] = ()
    drop_cap_size: float = 38  # characters this tall are drop caps
    icon_max: float = 14  # an icon fits in a 14 × 14 point square
    icon_reach: float = 40  # an icon belongs to text at most this far away on its line
    edge: float = 0.06  # running headers and page numbers live in the top/bottom 6% of a page
    repeat_share: float = 0.08  # an edge line repeated on 8% of the pages is furniture …
    repeat_min: int = 5  # … and on at least 5 pages


@dataclass(frozen=True)
class Slot:
    """An icon in a line: its shape signature (None if it has no shapes) and its label token."""

    sig: Signature | None
    token: str | None


@dataclass
class Line:
    page: int
    top: float
    bottom: float
    x0: float
    x1: float
    font: str
    size: float
    box: bool = False  # inside a filled box (sidebar)
    edge: bool = False  # in the top or bottom margin of its page
    parts: list[str | Slot] = field(default_factory=list)

    def render(self, catalog: dict[Signature, str]) -> str:
        """The line's text, each icon as `[token]`; an icon with no known token is left out."""
        out = []
        for part in self.parts:
            if isinstance(part, str):
                out.append(part)
            elif token := part.token or catalog.get(part.sig):
                out.append(f" [{token}] ")
            else:
                out.append(" ")
        return _SPACE_BEFORE_STOP.sub(r"\1", _SPACES.sub(" ", "".join(out))).strip()

    def plain(self) -> str:
        return self.render({})

    def unknown_icons(self, catalog: dict[Signature, str]) -> int:
        return sum(
            1 for p in self.parts if isinstance(p, Slot) and not p.token and p.sig not in catalog
        )

    def to_json(self) -> dict:
        return asdict(self)  # a Slot in `parts` becomes {"sig": …, "token": …}

    @classmethod
    def from_json(cls, data: dict) -> Line:
        parts = [
            p if isinstance(p, str) else Slot(_sig(p["sig"]), p["token"]) for p in data["parts"]
        ]
        return cls(**{**data, "parts": parts})


def _sig(raw) -> Signature | None:
    return None if raw is None else (tuple(raw[0]), raw[1])


def signature(shapes: list[Shape]) -> Signature:
    """An icon's shape: its paths' point counts, sorted, and its width/height to 0.1."""
    box = _bbox(shapes)
    ratio = round(box.width / box.height, 1) if box.height else 0.0
    return tuple(sorted(s.points for s in shapes)), ratio


def _bbox(objs: Iterable[Box]) -> Box:
    objs = list(objs)
    return Box(
        min(o.x0 for o in objs),
        max(o.x1 for o in objs),
        min(o.top for o in objs),
        max(o.bottom for o in objs),
    )


def _overlaps(a: Box, b: Box, pad: float = 0.0) -> bool:
    return (
        a.x0 < b.x1 + pad
        and a.x1 > b.x0 - pad
        and a.top < b.bottom + pad
        and a.bottom > b.top - pad
    )


def _clusters(shapes: list[Shape], rules: ExtractRules) -> list[list[Shape]]:
    """Small filled shapes grouped by touching: one group per drawn icon."""
    small = [s for s in shapes if s.width < rules.icon_max and s.height < rules.icon_max]
    groups: list[list[Shape]] = []
    boxes: list[Box] = []  # each group's bounding box, kept up to date
    for s in sorted(small, key=lambda s: (s.top, s.x0)):
        for i, b in enumerate(boxes):
            if _overlaps(b, s, pad=0.5):
                groups[i].append(s)
                boxes[i] = _bbox([b, s])
                break
        else:
            groups.append([s])
            boxes.append(Box(s.x0, s.x1, s.top, s.bottom))
    return groups


def icon_token(label: str) -> str | None:
    label = label.replace("\x00", "").strip().lower()
    return ICON_LABELS.get(label) or (label if label in METALS else None)


@dataclass
class _Icon:
    box: Box
    slot: Slot


def _icons_and_stats(
    page: Page, rules: ExtractRules, stats: Counter
) -> tuple[list[_Icon], list[tuple[Box, str]]]:
    """Icons on the page (labelled or not) and stat-value labels with their place."""
    clusters = [(g, _bbox(g)) for g in _clusters(page.shapes, rules)]
    tokens: dict[int, str] = {}  # cluster index -> label token
    icons: list[_Icon] = []
    stat_lines: list[tuple[Box, str]] = []
    by_mcid: dict[int, list[Box]] = defaultdict(list)
    for o in [*page.chars, *page.shapes]:
        if o.mcid is not None:
            by_mcid[o.mcid].append(o)
    for fig in page.figures:
        label = fig.label.replace("\x00", "").strip()
        token = icon_token(label)
        if not token and not _STAT_LABEL.match(label):
            stats["other labels"] += 1
            continue
        objs = [o for m in fig.mcids for o in by_mcid.get(m, ())]
        if not objs:
            stats["labels without shapes"] += 1
            continue
        where = _bbox(objs)
        if not token:
            stat_lines.append((where, label))
            stats["stat labels"] += 1
            continue
        hits = [i for i, (_, b) in enumerate(clusters) if _overlaps(b, where)]
        for i in hits:
            tokens[i] = token
        if not hits:  # drawn as something other than small shapes
            icons.append(_Icon(where, Slot(None, token)))
    for i, (group, where) in enumerate(clusters):
        icons.append(_Icon(where, Slot(signature(group), tokens.get(i))))
    return icons, stat_lines


def _kept_chars(page: Page, rules: ExtractRules, stats: Counter) -> tuple[list[Char], dict]:
    """Characters that are text, and drop-cap letters to put in front of a kept character."""
    chars = [
        c
        for c in page.chars
        if "Dingbat" not in c.font and not any(w in c.font for w in rules.watermark_fonts)
    ]
    kept: list[Char] = []
    prefix: dict[int, str] = {}
    pending = ""
    for i, c in enumerate(chars):
        if c.size >= rules.drop_cap_size and c.text.strip():
            following = next((n for n in chars[i + 1 :] if n.text.strip()), None)
            if following and following.text.lower() == c.text.lower():
                stats["drop caps"] += 1
            else:  # the only copy of the letter: it joins the word that follows
                pending += c.text
            continue
        if pending and c.text.strip():
            prefix[len(kept)] = pending
            pending = ""
        kept.append(c)
    return kept, prefix


def _place(icons: list[_Icon], chars: list[Char], rules: ExtractRules, stats: Counter):
    """Each icon goes after the nearest character on its left or before the one on its right."""
    before: dict[int, list[Slot]] = defaultdict(list)
    after: dict[int, list[Slot]] = defaultdict(list)
    for icon in icons:
        b = icon.box
        line = [i for i, c in enumerate(chars) if c.top - 1 < b.mid_y < c.bottom + 1]
        left = [i for i in line if b.x0 - rules.icon_reach < chars[i].x1 <= b.mid_x]
        right = [i for i in line if b.mid_x <= chars[i].x0 < b.x1 + rules.icon_reach]
        if not left and not right:
            if icon.slot.token:
                stats["labelled icons off text"] += 1
            continue  # unlabelled shapes away from text are decoration
        stats["icons labelled" if icon.slot.token else "icons unlabelled"] += 1
        best_left = max(left, key=lambda i: chars[i].x1, default=None)
        best_right = min(right, key=lambda i: chars[i].x0, default=None)
        gap_left = b.x0 - chars[best_left].x1 if best_left is not None else float("inf")
        gap_right = chars[best_right].x0 - b.x1 if best_right is not None else float("inf")
        if gap_left <= gap_right:
            after[best_left].append(icon.slot)
        else:
            before[best_right].append(icon.slot)
    return before, after


def _boxes(page: Page) -> list[Box]:
    area = page.width * page.height
    return [
        r
        for r in page.rects
        if r.width >= 40 and r.height >= 20 and r.width * r.height < 0.9 * area
    ]


def _new_line(page: Page, chars: list[Char], parts: list) -> Line | None:
    text_chars = [c for c in chars if c.text.strip()]
    if not text_chars and not any(isinstance(p, Slot) for p in parts):
        return None
    sized = text_chars or chars
    b = _bbox(sized)
    font = Counter(c.font for c in sized).most_common(1)[0][0]
    size = Counter(c.size for c in sized).most_common(1)[0][0]
    return Line(page.number, b.top, b.bottom, b.x0, b.x1, font, size, parts=parts)


def _lines(page: Page, chars: list[Char], prefix: dict, before: dict, after: dict) -> list[Line]:
    lines: list[Line] = []
    run: list[Char] = []
    parts: list[str | Slot] = []
    prev: Char | None = None

    def flush() -> None:
        if (line := _new_line(page, run, parts)) is not None:
            lines.append(line)

    for i, c in enumerate(chars):
        if prev is not None and (
            abs(c.top - prev.top) > prev.size * 0.6  # the next line
            or c.x0 < prev.x0 - 2  # back to the left: the next line or column
            or c.x0 - prev.x1 > c.size * 3  # a column gap on the same height
        ):
            flush()
            run, parts = [], []
        elif prev is not None and c.x0 - prev.x1 > c.size * 0.2 and " " not in (c.text, prev.text):
            parts.append(" ")
        parts.extend(before.get(i, []))
        parts.append(prefix.get(i, "") + c.text)
        parts.extend(after.get(i, []))
        run.append(c)
        prev = c
    flush()
    return lines


def _blocks(lines: list[Line], width: float) -> list[list[Line]]:
    """Runs of lines in stream order that go down one column without a big gap."""
    blocks: list[list[Line]] = []
    for line in lines:
        prev = blocks[-1][-1] if blocks else None
        if (
            prev is None
            or line.top < prev.top - 2  # back up the page
            or abs(line.x0 - prev.x0) > width * 0.25  # another column
            or line.top - prev.bottom > max(line.size, prev.size) * 2.5  # a gap: new block
        ):
            blocks.append([line])
        else:
            blocks[-1].append(line)
    return blocks


def reading_order(lines: list[Line], width: float) -> list[Line]:
    """Blocks in reading order: bands split by full-width blocks, read top to bottom; inside a
    band the left column top to bottom, then the right column. Streams often draw the right
    column first; the order inside a block stays the stream's (design D3)."""
    blocks = _blocks(lines, width)

    def top(block: list[Line]) -> float:
        return min(ln.top for ln in block)

    def wide(block: list[Line]) -> bool:
        return max(ln.x1 for ln in block) - min(ln.x0 for ln in block) > width * 0.5

    separators = sorted(top(b) for b in blocks if wide(b))

    def key(block: list[Line]) -> tuple:
        band = sum(1 for t in separators if t <= top(block))
        if wide(block):
            return band, -1, top(block)  # a separator opens its band
        column = (
            0 if (min(ln.x0 for ln in block) + max(ln.x1 for ln in block)) / 2 < width / 2 else 1
        )
        return band, column, top(block)

    return [ln for block in sorted(blocks, key=key) for ln in block]


def _insert_stat_lines(page: Page, lines: list[Line], stat_lines: list[tuple[Box, str]]) -> None:
    """A stat label goes after the last line above it in the same column."""
    for where, label in sorted(stat_lines, key=lambda s: s[0].top):
        line = Line(
            page.number, where.top, where.bottom, where.x0, where.x1, "", 0.0, parts=[label]
        )
        above = [
            i
            for i, ln in enumerate(lines)
            if ln.top < where.top and ln.x0 < where.x1 and ln.x1 > where.x0
        ]
        lines.insert(max(above) + 1 if above else len(lines), line)


def extract_page(page: Page, rules: ExtractRules) -> tuple[list[Line], Counter]:
    stats: Counter = Counter()
    if page.tag_error:
        stats["pages with tag errors"] += 1
    icons, stat_lines = _icons_and_stats(page, rules, stats)
    chars, prefix = _kept_chars(page, rules, stats)
    before, after = _place(icons, chars, rules, stats)
    lines = reading_order(_lines(page, chars, prefix, before, after), page.width)
    _insert_stat_lines(page, lines, stat_lines)
    boxes = _boxes(page)
    margin = rules.edge * page.height
    for line in lines:
        line.box = any(
            b.x0 <= (line.x0 + line.x1) / 2 <= b.x1 and b.top <= line.top <= b.bottom for b in boxes
        )
        line.edge = line.top < margin or line.bottom > page.height - margin
    return lines, stats


@dataclass
class BookExtract:
    pages: int
    lines: list[Line]
    stats: dict[str, int]
    tag_error_pages: list[int] = field(default_factory=list)

    def to_json(self) -> dict:
        return {
            "pages": self.pages,
            "stats": self.stats,
            "tag_error_pages": self.tag_error_pages,
            "lines": [line.to_json() for line in self.lines],
        }

    @classmethod
    def from_json(cls, data: dict) -> BookExtract:
        lines = [Line.from_json(line) for line in data["lines"]]
        return cls(
            pages=data["pages"],
            lines=lines,
            stats=dict(data["stats"]),
            tag_error_pages=list(data["tag_error_pages"]),
        )


def _furniture_key(line: Line) -> str:
    return _DIGITS.sub("", line.plain()).strip().lower()


def extract_book(pages: Iterable[Page], rules: ExtractRules) -> BookExtract:
    """Every page's lines in order; edge lines that repeat over the book are dropped."""
    stats: Counter = Counter()
    lines: list[Line] = []
    tag_errors: list[int] = []
    count = 0
    for page in pages:
        if page.tag_error:
            tag_errors.append(page.number)
        page_lines, page_stats = extract_page(page, rules)
        lines += page_lines
        stats.update(page_stats)
        count += 1
    seen: dict[str, set[int]] = defaultdict(set)
    for line in lines:
        if line.edge:
            seen[_furniture_key(line)].add(line.page)
    limit = max(rules.repeat_min, rules.repeat_share * count)
    furniture = {key for key, on in seen.items() if len(on) >= limit}
    kept = [ln for ln in lines if not (ln.edge and _furniture_key(ln) in furniture)]
    stats["furniture lines"] += len(lines) - len(kept)
    return BookExtract(count, kept, dict(sorted(stats.items())), tag_errors)

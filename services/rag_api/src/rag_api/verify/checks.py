"""Raw-source table verifier (offline). Ground truth is the PDF itself: `page.chars` and the ruling rectangles in `page.rects`
(`page.lines` is read too). A parser table is only a candidate; these checks accept or reject it.

A table is {"pages": [..], "cells": [{r, c, rs, cs, text}], "row_map": [[(page, local_row)], ..] | None}. `row_map` ties each
canonical row to the raw grid row(s) it came from (a row continued onto the next page has two). A hand-fixed table has none:
its rows no longer match the ruling, so only column checks apply to it."""

from __future__ import annotations

from bisect import bisect_right
from collections import Counter

RULE_MIN = 8.0  # points: a ruling shorter than this is a corner piece
RULE_MAX_THICK = 2.0
CLUSTER = 3.0  # rulings closer than this are one boundary (a border drawn as a double line)


def _clusters(values: list[float]) -> list[float]:
    out: list[list[float]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= CLUSTER:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def _long(o: dict) -> bool:
    """A thin piece lies along its longer side (a 0.5 x 2 piece of a vertical ruling is not a horizontal one)."""
    return o["x1"] - o["x0"] > o["bottom"] - o["top"]


def _runs(pieces: list[dict], horizontal: bool) -> list[tuple]:
    """Thin rects drawn as many short pieces become one ruling per line: pieces on the same line that touch are joined."""
    a, b = ("x0", "x1") if horizontal else ("top", "bottom")
    fix = (lambda o: (o["top"] + o["bottom"]) / 2) if horizontal else (lambda o: (o["x0"] + o["x1"]) / 2)
    out = []
    for pos in _clusters([fix(o) for o in pieces]):
        line = sorted((o for o in pieces if abs(fix(o) - pos) <= CLUSTER), key=lambda o: o[a])
        run = None
        for o in line + [None]:
            if run and (o is None or o[a] > run[1] + CLUSTER):
                if run[1] - run[0] >= RULE_MIN:
                    out.append((run[0], pos, run[1], pos, True) if horizontal else (pos, run[0], pos, run[1], False))
                run = None
            if o is not None:
                run = [o[a], o[b]] if run is None else [run[0], max(run[1], o[b])]
    return out


def _largest_component(rules: list[tuple]) -> list[tuple]:
    """The biggest group of rulings that touch each other (within CLUSTER points)."""
    parent = list(range(len(rules)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(rules):
        for j in range(i):
            b = rules[j]
            if a[0] - CLUSTER <= b[2] and b[0] - CLUSTER <= a[2] and a[1] - CLUSTER <= b[3] and b[1] - CLUSTER <= a[3]:
                parent[find(i)] = find(j)
    groups: dict[int, list[tuple]] = {}
    for i, r in enumerate(rules):
        groups.setdefault(find(i), []).append(r)
    return max(groups.values(), key=len, default=[])


def page_grid(page) -> dict:
    """Ruling grid of one page: column boundaries `xs`, row boundaries `ys`, and every char as (row, col, char) inside it."""
    rules = _runs([o for o in [*page.rects, *page.lines] if _long(o) and o["bottom"] - o["top"] <= RULE_MAX_THICK], True)
    rules += _runs([o for o in [*page.rects, *page.lines] if not _long(o) and o["x1"] - o["x0"] <= RULE_MAX_THICK], False)
    rules = _largest_component(rules)  # a stray mark inside a cell is not part of the table's ruling
    xs = _clusters([(r[0] + r[2]) / 2 for r in rules if not r[4]])
    ys = _clusters([(r[1] + r[3]) / 2 for r in rules if r[4]])
    chars = []
    for ch in page.chars:
        if not ch["text"].strip():
            continue
        c = bisect_right(xs, (ch["x0"] + ch["x1"]) / 2) - 1
        r = bisect_right(ys, (ch["top"] + ch["bottom"]) / 2) - 1
        if 0 <= c < len(xs) - 1 and 0 <= r < len(ys) - 1:
            chars.append((r, c, ch["text"]))
    return {"xs": xs, "ys": ys, "chars": chars}


def _bag(text: str) -> Counter:
    return Counter("".join(text.split()))


def check_table(table: dict, grids: dict[int, dict]) -> list[dict]:
    """Violations of one table against the raw grids ({page: page_grid}). Empty list: the table is consistent with the source."""
    cells, rm = table["cells"], table.get("row_map")
    bad = []
    add = lambda code, where, detail="": bad.append({"check": code, "where": where, "detail": detail})
    pages = table["pages"]
    ncols = len(grids[pages[0]]["xs"]) - 1
    nrows = len(rm) if rm else max((c["r"] + c["rs"] for c in cells), default=0)
    # V2 grid: spans stay inside the grid and no two cells share a position
    seen: dict[tuple[int, int], int] = {}
    for i, c in enumerate(cells):
        if c["r"] < 0 or c["c"] < 0 or c["rs"] < 1 or c["cs"] < 1 or c["r"] + c["rs"] > nrows or c["c"] + c["cs"] > ncols:
            add("V2_grid", i, "span outside the grid")
        for r in range(c["r"], c["r"] + c["rs"]):
            for k in range(c["c"], c["c"] + c["cs"]):
                if (r, k) in seen:
                    add("V2_grid", i, f"overlaps cell {seen[r, k]}")
                seen[r, k] = i
    # V5 every canonical row holds text
    for r in range(nrows):
        if not any(c["r"] <= r < c["r"] + c["rs"] and c["text"].strip() for c in cells):
            add("V5_empty_row", r)
    # V1 characters of the table = characters of the cells
    raw_all = Counter(ch for p in pages for _, _, ch in grids[p]["chars"])
    if (cell_all := sum((_bag(c["text"]) for c in cells), Counter())) != raw_all:
        add("V1_conservation", None, f"missing {sum((raw_all - cell_all).values())}, extra {sum((cell_all - raw_all).values())}")
    if rm:  # V6 a canonical row maps to at most one raw row per page (more is a row merge; two pages is a continuation join)
        for r, parts in enumerate(rm):
            if len({p for p, _ in parts}) != len(parts):
                add("V6_row_merge", r, "two raw rows of one page in one row")
    if rm:  # V3 each cell holds exactly the characters of its raw region
        owned = set()
        for i, c in enumerate(cells):
            rows = {(p, lr) for r in range(c["r"], min(c["r"] + c["rs"], nrows)) for p, lr in rm[r]}
            cols = range(c["c"], c["c"] + c["cs"])
            owned |= {(p, lr, k) for p, lr in rows for k in cols}
            raw = Counter(ch for p in pages for r, k, ch in grids[p]["chars"] if (p, r) in rows and k in cols)
            if raw != _bag(c["text"]):
                add("V3_region", i, f"cell r{c['r']} c{c['c']} differs from its raw region")
        for p in pages:
            stray = [(r, k) for r, k, _ in grids[p]["chars"] if (p, r, k) not in owned]
            if stray:
                add("V3_uncovered", p, f"{len(stray)} raw chars in no cell")
    else:  # V4 hand-fixed: a cell's characters must lie in the columns it spans
        for i, c in enumerate(cells):
            raw = Counter(ch for p in pages for _, k, ch in grids[p]["chars"] if c["c"] <= k < c["c"] + c["cs"])
            if _bag(c["text"]) - raw:
                add("V4_column", i, f"cell r{c['r']} c{c['c']} holds characters absent from its columns")
    return bad

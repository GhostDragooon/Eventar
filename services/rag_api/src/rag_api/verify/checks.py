"""Raw-source table verifier `verifier-v1` (offline). Ground truth is the PDF itself: `page.chars` and the ruling lines in
`page.rects` and `page.lines`. A parser table is only a candidate; these checks flag it and never change it.

A table is {"pages": [..], "cells": [{r, c, rs, cs, text}], "row_map": [[(page, ruled_row)], ..]}. `row_map[r]` names the ruled
row(s) of the source that row r came from: two when a row continues on the next page, and the same one for several rows when
one ruled row holds several rows of text.

V1_lost       source text that is in no cell
V2_grid       a span outside the grid, or two cells on one position (a blank position may have no cell)
V3_text       a cell's text is not the source text of its place, in reading order, spaces included
V4_ruling     a ruling inside a cell, or no ruling between two cells
V5_empty_row  a row in which no text starts
V6_item_codes two or more item codes start a line in one cell (the code pattern comes from the table's own column 0)

Known limits: one table per page (only the largest group of touching rulings is read); the columns are the ruled columns, and
their count is taken from the first page; a character drawn twice for bold may raise V1 or V3."""

from __future__ import annotations

import re
from bisect import bisect_right

VERIFIER_VERSION = "verifier-v1"
RULE_MIN = 8.0  # points: a ruling shorter than this is a corner piece
RULE_MAX_THICK = 2.0
CLUSTER = 3.0  # rulings closer than this are one boundary (a border drawn as a double line)
LINE_TOL = 3.0  # characters whose tops differ by less than this are on one text line
GAP = 3.0  # a horizontal gap wider than this is a space even without a space character
CODE = re.compile(r"[A-Za-z]?\d+(?:\.\d+)*|[A-Za-z]")  # what an item code can look like: B, B1, 3, 2.4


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
    """Ruling grid of one page: column boundaries `xs`, row boundaries `ys`, which stretches of them are drawn (`h` holds
    (boundary, col), `v` holds (row, boundary)), and every character inside as (row, col, top, x0, x1, text)."""
    thin = [o for o in [*page.rects, *page.lines] if min(o["bottom"] - o["top"], o["x1"] - o["x0"]) <= RULE_MAX_THICK]
    # a stray mark inside a cell is not part of the table's ruling
    rules = _largest_component(_runs([o for o in thin if _long(o)], True) + _runs([o for o in thin if not _long(o)], False))
    xs = _clusters([r[0] for r in rules if not r[4]])
    ys = _clusters([r[1] for r in rules if r[4]])
    h, v = set(), set()
    for x0, top, x1, bottom, horizontal in rules:
        if horizontal:
            i = min(range(len(ys)), key=lambda k: abs(ys[k] - top))
            h |= {(i, c) for c in range(len(xs) - 1) if x0 <= (xs[c] + xs[c + 1]) / 2 <= x1}
        else:
            j = min(range(len(xs)), key=lambda k: abs(xs[k] - x0))
            v |= {(r, j) for r in range(len(ys) - 1) if top <= (ys[r] + ys[r + 1]) / 2 <= bottom}
    chars = []
    for ch in page.chars:
        c = bisect_right(xs, (ch["x0"] + ch["x1"]) / 2) - 1
        r = bisect_right(ys, (ch["top"] + ch["bottom"]) / 2) - 1
        if 0 <= c < len(xs) - 1 and 0 <= r < len(ys) - 1:
            chars.append((r, c, ch["top"], ch["x0"], ch["x1"], ch["text"]))
    return {"xs": xs, "ys": ys, "h": h, "v": v, "chars": chars}


def _norm(text: str) -> str:
    return " ".join(text.split())


def _lines(grids: dict[int, dict], region: set[tuple[int, int, int]]) -> list[str]:
    """Source text of a set of (page, row, col) places as text lines in reading order, runs of white space as one space."""
    out = []
    for p in sorted({p for p, _, _ in region}):
        lines: list[list[tuple]] = []
        for ch in sorted((x for x in grids[p]["chars"] if (p, x[0], x[1]) in region), key=lambda x: x[2]):
            if lines and ch[2] - lines[-1][0][2] < LINE_TOL:
                lines[-1].append(ch)
            else:
                lines.append([ch])
        for line in lines:
            line.sort(key=lambda x: x[3])
            text = "".join((" " if i and ch[3] - line[i - 1][4] > GAP else "") + ch[5] for i, ch in enumerate(line))
            if _norm(text):
                out.append(_norm(text))
    return out


def _take(lines: list[str], text: str) -> int | None:
    """How many whole lines from the start of `lines` make `text`; None when no number does."""
    return next((n for n in range(len(lines) + 1) if " ".join(lines[:n]) == _norm(text)), None)


def _item_codes(cells: list[dict], text_lines: list[list[str]]) -> dict[int, list[str]]:
    """Cells in which two or more item codes start a line. Only codes shaped like one in column 0 count ("B1" -> "A9")."""
    def shape(code):
        return re.sub(r"[a-z]", "a", re.sub(r"[A-Z]", "A", re.sub(r"\d+", "9", code)))

    shapes = {shape(x.strip()) for c, own in zip(cells, text_lines, strict=True) if c["c"] == 0 for x in own if CODE.fullmatch(x.strip())}
    out = {}
    for i, own in enumerate(text_lines):
        starts = [m[1] for x in own if (m := re.match(rf"\s*({CODE.pattern})[.)]?(?:\s|$)", x))]
        if len(codes := sorted({x for x in starts if shape(x) in shapes})) > 1:
            out[i] = codes
    return out


def check_table(table: dict, grids: dict[int, dict]) -> list[dict]:
    """Flags of one table against the raw grids ({page: page_grid}). Empty list: the table agrees with the source.
    `where` is a cell index for V2, V3, V4 and V6, a row for V5 and a page for V1."""
    cells, rm = table["cells"], [[tuple(x) for x in parts] for parts in table["row_map"]]
    bad = []

    def add(code, where, detail):
        bad.append({"check": code, "where": where, "detail": detail})

    ncols, nrows = len(grids[table["pages"][0]]["xs"]) - 1, len(rm)
    at: dict[tuple[int, int], int] = {}
    regions = []
    for i, c in enumerate(cells):
        rows, cols = range(c["r"], c["r"] + c["rs"]), range(c["c"], c["c"] + c["cs"])
        if not rows or not cols or rows[0] < 0 or cols[0] < 0 or rows[-1] >= nrows or cols[-1] >= ncols:
            add("V2_grid", i, "span outside the grid")
        for pos in ((r, k) for r in rows for k in cols):
            if pos in at:
                add("V2_grid", i, f"overlaps cell {at[pos]}")
            at.setdefault(pos, i)
        regions.append({(p, lr, k) for r in rows if 0 <= r < nrows for p, lr in rm[r] for k in cols})

    for r in range(nrows):
        if not any(c["r"] == r and c["text"].strip() for c in cells):
            add("V5_empty_row", r, "no text starts in this row")

    # Cells that share a place in one ruled row are rows split by hand or by the parser: together they must use up the
    # source lines in order, each a whole number of lines, none of them blank.
    text_lines = [c["text"].splitlines() for c in cells]  # the source lines instead, once a cell matches them: a parser may join lines
    left = set(range(len(cells)))
    while left:
        group, region = set(), set(regions[min(left)])
        while grown := {i for i in left if i == min(left) or regions[i] & region} - group:
            group |= grown
            region |= set().union(*(regions[i] for i in grown))
        left -= group
        lines = _lines(grids, region)
        for i in sorted(group, key=lambda i: (cells[i]["r"], cells[i]["c"])):
            if len(group) > 1 and not cells[i]["text"].strip():
                add("V3_text", i, "blank part of a split cell")
            if (n := _take(lines, cells[i]["text"])) is None:
                add("V3_text", i, "differs from the source text of its place")
                break  # the lines after this one can no longer be matched to a cell
            text_lines[i], lines = lines[:n], lines[n:]
        else:
            if lines:
                add("V3_text", max(group), f"{len(lines)} source lines missing")

    owned = set().union(*regions) if regions else set()
    for p in table["pages"]:
        if n := sum(1 for x in grids[p]["chars"] if x[5].strip() and (p, x[0], x[1]) not in owned):
            add("V1_lost", p, f"{n} characters in no cell")

    def ruled(a, b, k):  # is a ruling drawn between ruled rows a and b of one page, in column k
        return any((y, k) in grids[a[0]]["h"] for y in range(a[1] + 1, b[1] + 1))

    wrong = set()
    for (r, k), i in at.items():
        if not (0 <= r < nrows and 0 <= k < ncols):
            continue
        for p, lr in rm[r]:
            if k and (j := at.get((r, k - 1))) is not None and ((lr, k) in grids[p]["v"]) == (i == j):
                wrong.add((i, "a ruling crosses the cell" if i == j else "no ruling on its left side"))
        steps = [(i, a, b) for a, b in zip(rm[r], rm[r][1:])]  # one row made of several ruled rows
        if r + 1 < nrows and rm[r] and rm[r + 1] and (j := at.get((r + 1, k))) is not None:
            steps.append((j, rm[r][-1], rm[r + 1][0]))
        for j, a, b in steps:
            if a[0] != b[0]:  # a row may continue only from the last ruled row of a page to the first of the next
                if i == j and (a[1] != len(grids[a[0]]["ys"]) - 2 or b[1] != 0):
                    wrong.add((i, "joined across pages away from the page break"))
            elif a != b and ruled(a, b, k) == (i == j):
                wrong.add((i, "a ruling crosses the cell" if i == j else "no ruling below it"))
    for i, why in sorted(wrong):
        add("V4_ruling", i, why)

    for i, codes in _item_codes(cells, text_lines).items():
        add("V6_item_codes", i, f"{len(codes)} item codes start a line")
    return bad

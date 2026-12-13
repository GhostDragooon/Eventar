"""Known-fault mutators for the verifier proof (offline). Each takes a table {pages, cells, row_map} and returns a mutated copy,
or None when the mutation changes nothing (an equivalent mutant is never scored). Table text is never altered except by
`sub_char`, `swap_cells` and `merge_rows`, which are the faults they model."""

from __future__ import annotations

from copy import deepcopy


def _copy(t: dict) -> dict:
    return deepcopy({k: t[k] for k in ("pages", "cells", "row_map")})


def _nrows(t: dict) -> int:
    return len(t["row_map"]) if t["row_map"] else max(c["r"] + c["rs"] for c in t["cells"])


def merge_rows(t: dict, r: int) -> dict | None:
    """Rows r and r+1 become one row; texts of cells in the same column are joined."""
    n = _nrows(t)
    if not 0 <= r < n - 1:
        return None
    m = _copy(t)
    keep: list[dict] = []
    for c in m["cells"]:
        if c["r"] == r + 1 and (twin := next((x for x in m["cells"] if x["r"] == r and x["c"] == c["c"]), None)):
            twin["text"] = (twin["text"] + " " + c["text"]).strip()
            continue
        if c["r"] > r:
            c["r"] -= 1
        elif c["r"] + c["rs"] > r + 1:  # starts above and spans past r: now one row shorter
            c["rs"] -= 1
        keep.append(c)
    m["cells"] = keep
    if m["row_map"]:
        m["row_map"][r] += m["row_map"].pop(r + 1)
    return m


def alter_span(t: dict, i: int, d_rs: int, d_cs: int) -> dict | None:
    m = _copy(t)
    c, old = m["cells"][i % len(m["cells"])], t["cells"][i % len(t["cells"])]
    c["rs"], c["cs"] = max(1, c["rs"] + d_rs), max(1, c["cs"] + d_cs)
    return m if (c["rs"], c["cs"]) != (old["rs"], old["cs"]) else None


def split_span(t: dict, i: int) -> dict | None:
    """A spanning cell is cut to one grid position; an empty cell takes the next position it covered."""
    spans = [k for k, c in enumerate(t["cells"]) if c["rs"] > 1 or c["cs"] > 1]
    if not spans:
        return None
    m = _copy(t)
    c = m["cells"][spans[i % len(spans)]]
    if c["cs"] > 1:
        m["cells"].append({"r": c["r"], "c": c["c"] + 1, "rs": 1, "cs": c["cs"] - 1, "text": ""})
        c["cs"] = 1
    else:
        m["cells"].append({"r": c["r"] + 1, "c": c["c"], "rs": c["rs"] - 1, "cs": 1, "text": ""})
        c["rs"] = 1
    return m


def swap_cells(t: dict, i: int, j: int) -> dict | None:
    n = len(t["cells"])
    i, j = i % n, j % n
    if t["cells"][i]["text"] == t["cells"][j]["text"]:
        return None
    m = _copy(t)
    m["cells"][i]["text"], m["cells"][j]["text"] = m["cells"][j]["text"], m["cells"][i]["text"]
    return m


def sub_char(t: dict, i: int, k: int, ch: str) -> dict | None:
    """One non-space character of a cell's text becomes `ch`."""
    m = _copy(t)
    text = m["cells"][i % len(m["cells"])]["text"]
    spots = [p for p, x in enumerate(text) if not x.isspace() and x != ch]
    if not spots or ch.isspace():
        return None
    p = spots[k % len(spots)]
    m["cells"][i % len(m["cells"])]["text"] = text[:p] + ch + text[p + 1:]
    return m


def drop_continuation(t: dict) -> dict | None:
    """The rows that came from the last page of a joined table, or the last row of a one-page table, are lost."""
    n, rm = _nrows(t), t["row_map"]
    last = t["pages"][-1]
    first = next((r for r in range(n) if rm and {p for p, _ in rm[r]} == {last}), n - 1) if len(t["pages"]) > 1 else n - 1
    if first <= 0:
        return None
    m = _copy(t)
    m["cells"] = [c for c in m["cells"] if c["r"] < first]
    for c in m["cells"]:
        c["rs"] = min(c["rs"], first - c["r"])
    if m["row_map"]:
        del m["row_map"][first:]
    return m


def add_empty_row(t: dict, at: int) -> dict:
    n = _nrows(t)
    at %= n + 1
    m = _copy(t)
    for c in m["cells"]:
        if c["r"] >= at:
            c["r"] += 1
        elif c["r"] + c["rs"] > at:
            c["rs"] += 1
    ncols = max(c["c"] + c["cs"] for c in m["cells"])
    covered = {(c["r"] + a, c["c"] + b) for c in m["cells"] for a in range(c["rs"]) for b in range(c["cs"])}
    m["cells"] += [{"r": at, "c": k, "rs": 1, "cs": 1, "text": ""} for k in range(ncols) if (at, k) not in covered]
    if m["row_map"]:
        m["row_map"].insert(at, [])
    return m

"""Verifier v1 on synthetic pages (no corpus text). Each claim about what a check catches is tested here, not assumed."""

import pytest

from rag_api.verify import mutate as M
from rag_api.verify.checks import check_table, page_grid


class Page:
    def __init__(self, rects, chars):
        self.rects, self.lines, self.chars = rects, [], chars


def rule(x0, top, x1, bottom):
    return {"x0": x0, "top": top, "x1": x1, "bottom": bottom}


def ink(text, x, top):
    return {"text": text, "x0": x, "x1": x + 6, "top": top, "bottom": top + 10}


def frame(xs, ys, pieces=1, gap=0.0):
    """Ruling of a grid, each rule drawn as `pieces` touching pieces."""
    out = []
    for y in ys:
        step = (xs[-1] - xs[0]) / pieces
        out += [rule(xs[0] + i * step, y, xs[0] + (i + 1) * step - gap, y + 0.5) for i in range(pieces)]
    for x in xs:
        step = (ys[-1] - ys[0]) / pieces
        out += [rule(x, ys[0] + i * step, x + 0.5, ys[0] + (i + 1) * step - gap) for i in range(pieces)]
    return out


def word(text, x, top):
    """Characters 6 pt apart; a space is a 6 pt gap, not a character (as in most PDFs)."""
    return [ink(ch, x + 6 * i, top) for i, ch in enumerate(text) if ch != " "]


def table(rows, ruled=(0, 1, 2), codes=False):
    """A 2-column table of `rows` ((col0, col1) per ruled row, text lines separated by '|') plus its page grid."""
    ys = [0, 100, 200, 300][: len(rows) + 1]
    chars = [ch for r, row in enumerate(rows) for k, cell in enumerate(row) for n, ln in enumerate(cell.split("|")) if ln
             for ch in word(ln, 10 + 100 * k, ys[r] + 5 + 14 * n)]
    return Page(frame([0, 100, 200], ys), chars)


def tab(cells, row_map, page=1):
    return {"pages": [page], "row_map": row_map, "cells": [{"r": r, "c": c, "rs": rs, "cs": cs, "text": t} for r, c, rs, cs, t in cells]}


def flags(t, p):
    return sorted({v["check"] for v in check_table(t, {1: page_grid(p)})})


P = table([("ab", "cd"), ("ef", "gh")])
T = tab([(0, 0, 1, 1, "ab"), (0, 1, 1, 1, "cd"), (1, 0, 1, 1, "ef"), (1, 1, 1, 1, "gh")], [[(1, 0)], [(1, 1)]])
GRID = {1: page_grid(P)}


def test_clean_table_has_no_flags():
    assert flags(T, P) == []


def test_each_known_fault_is_flagged_by_its_check():
    codes = lambda m: {v["check"] for v in check_table(m, GRID)}
    assert "V4_ruling" in codes(M.merge_rows(T, 0))  # a ruling lies between the two merged rows
    assert "V3_text" in codes(M.sub_char(T, 0, 0, "z"))
    assert "V3_text" in codes(M.swap_cells(T, 0, 1))
    assert "V1_lost" in codes(M.drop_continuation(T))
    assert "V5_empty_row" in codes(M.add_empty_row(T, 1))
    assert "V2_grid" in codes(M.alter_span(T, 1, 0, 1))


def test_reading_order_and_spaces_matter():
    p = table([("ab cd", "x")])
    assert flags(tab([(0, 0, 1, 1, "ab cd"), (0, 1, 1, 1, "x")], [[(1, 0)]]), p) == []
    assert flags(tab([(0, 0, 1, 1, "abcd"), (0, 1, 1, 1, "x")], [[(1, 0)]]), p) == ["V3_text"]  # a lost space
    assert flags(tab([(0, 0, 1, 1, "cd ab"), (0, 1, 1, 1, "x")], [[(1, 0)]]), p) == ["V3_text"]  # wrong order


def test_ruled_row_split_only_at_a_text_line_boundary():
    p = table([("ab|cd", "x")])
    ok = tab([(0, 0, 1, 1, "ab"), (1, 0, 1, 1, "cd"), (0, 1, 1, 1, "x")], [[(1, 0)], [(1, 0)]])
    assert flags(ok, p) == []
    mid = tab([(0, 0, 1, 1, "a"), (1, 0, 1, 1, "b cd"), (0, 1, 1, 1, "x")], [[(1, 0)], [(1, 0)]])
    assert "V3_text" in flags(mid, p)


def test_ruling_pieces_that_touch_are_one_ruling():  # fixed bug 1
    pieces = Page(frame([0, 100, 200], [0, 100, 200], pieces=5), P.chars)
    assert [round(x) for x in page_grid(pieces)["xs"]] == [0, 100, 200]
    assert [round(y) for y in page_grid(pieces)["ys"]] == [0, 100, 200]


def test_a_stray_mark_inside_a_cell_is_not_ruling():  # fixed bug 2
    stray = Page(P.rects + [rule(50, 20, 51, 40), rule(30, 60, 50, 61)], P.chars)
    assert page_grid(stray)["xs"] == page_grid(P)["xs"] and page_grid(stray)["ys"] == page_grid(P)["ys"]


def test_a_double_line_border_is_one_boundary():  # fixed bug 3
    double = Page(P.rects + frame([0, 100, 200], [2, 102, 202]), P.chars)
    assert len(page_grid(double)["xs"]) == 3 and len(page_grid(double)["ys"]) == 3


ITEMS = table([("B", "Self study"), ("B1|B2", "Reading|Courses")])
ONE = tab([(0, 0, 1, 1, "B"), (0, 1, 1, 1, "Self study"), (1, 0, 1, 1, "B1\nB2"), (1, 1, 1, 1, "Reading\nCourses")], [[(1, 0)], [(1, 1)]])
SPLIT = tab([(0, 0, 1, 1, "B"), (0, 1, 1, 1, "Self study"), (1, 0, 1, 1, "B1"), (1, 1, 1, 1, "Reading"), (2, 0, 1, 1, "B2"), (2, 1, 1, 1, "Courses")],
            [[(1, 0)], [(1, 1)], [(1, 1)]])


def test_item_codes_two_codes_starting_lines_in_one_cell_are_flagged_and_a_split_is_not():
    assert flags(ONE, ITEMS) == ["V6_item_codes"]
    assert flags(SPLIT, ITEMS) == []


def test_item_code_in_the_middle_of_a_sentence_is_ignored_and_the_pattern_comes_from_column_0():
    mid = table([("B", "x"), ("B1", "see B2 or B3|then C9")])
    t = tab([(0, 0, 1, 1, "B"), (0, 1, 1, 1, "x"), (1, 0, 1, 1, "B1"), (1, 1, 1, 1, "see B2 or B3\nthen C9")], [[(1, 0)], [(1, 1)]])
    assert flags(t, mid) == []
    text = "3 a\n4 b"  # the same two lines: codes in a table whose column 0 carries digits, plain words in one that carries letters
    cells = [(0, 0, 1, 1, "1"), (0, 1, 1, 1, "x"), (1, 0, 1, 1, "2"), (1, 1, 1, 1, text)]
    assert flags(tab(cells, [[(1, 0)], [(1, 1)]]), table([("1", "x"), ("2", "a|b")])) != []  # lines read "a" and "b" on the page: V3
    assert flags(tab(cells, [[(1, 0)], [(1, 1)]]), table([("1", "x"), ("2", "3 a|4 b")])) == ["V6_item_codes"]
    letters = [(0, 0, 1, 1, "B"), (0, 1, 1, 1, "x"), (1, 0, 1, 1, "B1"), (1, 1, 1, 1, text)]
    assert flags(tab(letters, [[(1, 0)], [(1, 1)]]), table([("B", "x"), ("B1", "3 a|4 b")])) == []


@pytest.mark.xfail(strict=True, reason="known limit: a spanning cell cut to one row leaves a grid position in no cell; blank positions "
                   "may legitimately have no cell (OPS p10-11), so no check flags it")
def test_span_shrunk_to_one_row_is_not_flagged():
    p = table([("a", "b"), ("", "c")])
    t = tab([(0, 0, 2, 1, "a"), (0, 1, 1, 1, "b"), (1, 1, 1, 1, "c")], [[(1, 0)], [(1, 1)]])
    assert flags(t, p) == []
    assert flags(M.alter_span(t, 0, -1, 0), p) != []

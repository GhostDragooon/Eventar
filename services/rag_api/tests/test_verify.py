"""Verifier checks on a synthetic 2x2 grid (no corpus text): the clean table passes; each known fault is caught by its check."""

from rag_api.verify import mutate as M
from rag_api.verify.checks import check_table

GRID = {1: {"xs": [0, 10, 20], "ys": [0, 10, 20], "chars": [(0, 0, "a"), (0, 1, "b"), (1, 0, "c"), (1, 1, "d")]}}
T = {"pages": [1], "row_map": [[(1, 0)], [(1, 1)]],
     "cells": [{"r": r, "c": c, "rs": 1, "cs": 1, "text": t} for (r, c), t in zip([(0, 0), (0, 1), (1, 0), (1, 1)], "abcd")]}


def codes(t):
    return {v["check"] for v in check_table(t, GRID)}


def test_clean_and_faults():
    assert codes(T) == set()
    assert "V6_row_merge" in codes(M.merge_rows(T, 0))
    assert "V1_conservation" in codes(M.sub_char(T, 0, 0, "z"))
    assert "V1_conservation" in codes(M.drop_continuation(T))
    assert "V5_empty_row" in codes(M.add_empty_row(T, 1))
    assert "V3_region" in codes(M.swap_cells(T, 0, 1))
    assert "V2_grid" in codes(M.alter_span(T, 1, 0, 1))

"""Anchor guard and cell ranges, on a synthetic table (no corpus text)."""

from evaluation.anchors import guard, locate, norm, range_text

T = {"cells": [
    {"r": 0, "c": 0, "rs": 1, "cs": 1, "text": "Rate"}, {"r": 0, "c": 1, "rs": 1, "cs": 1, "text": "Cap"},
    {"r": 1, "c": 0, "rs": 1, "cs": 1, "text": "Maximum 6 Points for each first author and 3 Points for each co-\nauthor."},
    {"r": 1, "c": 1, "rs": 1, "cs": 1, "text": "20 per cycle"},
    {"r": 2, "c": 0, "rs": 1, "cs": 1, "text": "Maximum 6 Points for each first author"}, {"r": 2, "c": 1, "rs": 1, "cs": 1, "text": "8 per day"}]}


def test_normaliser_closes_a_wrap_gap_and_leaves_real_hyphen_and_spaces():
    assert norm("co- author") == norm("co-author") == "co-author"
    assert norm("a\n  b") == "a b" and norm("well-known case") == "well-known case"


def test_locate_gives_the_smallest_range_and_refuses_zero_or_two_matches():
    assert locate(T, "3 Points for each co- author") == {"rows": [1, 1], "cols": [0, 0]}
    assert locate(T, "Rate Cap") == {"rows": [0, 0], "cols": [0, 1]}
    assert locate(T, "Maximum 6 Points for each first author") is None  # twice
    assert locate(T, "not in the table") is None


def test_range_text_reads_row_by_row():
    assert range_text(T, [0, 1], [0, 1]).startswith("Rate Cap Maximum 6 Points")
    assert range_text(T, [2, 2], [1, 1]) == "8 per day"


def test_guard_needs_the_whole_quote_or_the_key_and_the_key_wins_only_when_it_exists():
    quote = "Maximum 6 Points for each first author and 3 Points for each co- author."
    assert guard(quote, range_text(T, [1, 1], [0, 0])) is None  # wrap artefact is not a failure
    assert guard(quote, "author and 3 Points for each co-", key="3 Points for each co- author") == "anchor lacks the key"
    assert guard(quote, "Maximum 6 Points for each first", key=None) == "anchor lacks the whole approved quote"
    assert guard(quote, "x 3 Points for each co-author y", key="3 Points for each co- author") is None

from evaluation.passages import chunk, passages, recall_at

SHA, OTHER = "a" * 64, "b" * 64


def anchor(quote, sha=SHA, **extra):
    return {"quote": quote, "pdf_sha256": sha, **extra}


def pool():
    return {
        "t1": chunk(SHA, "alpha beta gamma", None, ["1 Intro"]),
        "r1": chunk(SHA, "row one", {"table_id": "T", "row": 1}, ["2 Table"]),
        "r2": chunk(SHA, "row two", {"table_id": "T", "row": 2}, ["2 Table"]),
        "r3": chunk(SHA, "row three", {"table_id": "T", "rows": [3, 3]}, ["2 Table"]),
        "tx": chunk(SHA, "table without rows", {"table_id": "T"}, []),
        "x1": chunk(OTHER, "alpha beta gamma", None, ["1 Intro"]),
    }


def test_quote_in_one_chunk_is_one_passage_of_its_own_source():
    (p,) = passages([anchor("Alpha  Beta")], pool())
    assert p("t1") and not p("x1") and not p("r1")


def test_multi_row_anchor_is_one_passage_per_row_and_full_credit_needs_all_rows():
    ps = passages([anchor("rows one to three", cell_range={"table_id": "T", "rows": [1, 3]})], pool())
    assert len(ps) == 3
    assert recall_at(["r1", "r2", "r3"], ps, 5) == 1
    assert recall_at(["r1", "t1", "r3"], ps, 5) == 2 / 3
    assert recall_at(["tx"], ps, 5) == 0  # a table chunk that names no row finds none
    assert recall_at(["r1", "r2", "t1", "x1", "r3"], ps, 4) == 2 / 3  # a row past k earns nothing


def test_a_row_missing_from_the_index_loses_the_case():
    assert passages([anchor("nope", cell_range={"table_id": "T", "rows": [1, 9]})], pool()) == []


def test_heading_only_quote_is_found_by_any_chunk_under_the_heading_of_that_source():
    (p,) = passages([anchor("2 table")], pool())
    assert p("r1") and p("r3") and not p("t1")
    (p,) = passages([anchor("1 intro", sha=OTHER)], pool())
    assert p("x1") and not p("t1")


def test_quote_in_no_chunk_and_no_heading_loses_the_case():
    assert passages([anchor("absent entirely")], pool()) == []
    assert passages([anchor("alpha beta gamma"), anchor("absent entirely")], pool()) == []

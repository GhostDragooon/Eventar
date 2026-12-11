import dataclasses
import hashlib
import json
from pathlib import Path

import pytest

from rag_api.chunkers.hierarchical import (
    KNOWN_GAPS,
    canonical_text,
    chunk,
    coverage,
    path_flags,
    qc_chunks,
    section_paths,
    token_count,
)
from rag_api.parsers.pdf import Element, occurrences, parse_pdf, qc_parse

REPO_ROOT = Path(__file__).resolve().parents[3]
CORPUS = REPO_ROOT / "scratch-demo" / "rag-corpus"
MANIFEST = Path(__file__).resolve().parents[1] / "evaluation" / "corpus_manifest.json"
META = {"body_short_name": "HKCP", "source_title": "T", "declared_version": "v1", "effective_from": None}


def words(n: int, tag: str = "w") -> str:
    return " ".join(f"{tag}{i}" for i in range(n))


def build(*specs) -> list[Element]:
    """specs: (element_type, text, level, number[, page])."""
    return [
        Element(i, s[0], s[1], s[4] if len(s) > 4 else 1, i + 1, i + 1, s[2], s[3])
        for i, s in enumerate(specs)
    ]


def children(chunks):
    return [c for c in chunks if c.parent_key is not None]


def parents(chunks):
    return [c for c in chunks if c.parent_key is None]


def test_skipped_heading_level():
    els = build(
        ("heading", "1 Alpha", 3, "1"),
        ("heading", "1.1.1 Gamma", 5, "1.1.1"),
        ("paragraph", words(70, "g"), None, None),
        ("heading", "1.2 Beta", 4, "1.2"),
        ("paragraph", words(70, "b"), None, None),
    )
    assert section_paths(els) == [
        ["1 Alpha"],
        ["1 Alpha", "1.1.1 Gamma"],
        ["1 Alpha", "1.1.1 Gamma"],
        ["1 Alpha", "1.2 Beta"],
        ["1 Alpha", "1.2 Beta"],
    ]
    out = chunk(els, **META)
    assert [c.section_path for c in children(out)] == [["1 Alpha", "1.1.1 Gamma"], ["1 Alpha", "1.2 Beta"]]
    # "1 Alpha" holds no body, so it emits nothing.
    assert len(parents(out)) == 2


def test_split_at_sentence_end():
    s1, s2 = words(299, "a") + ".", words(299, "b") + "."
    out = chunk(build(("paragraph", f"{s1} {s2}", None, None)), **META)
    assert [c.text for c in children(out)] == [s1, s2]
    assert [c.token_count for c in children(out)] == [300, 300]


def test_split_whitespace_fallback():
    text = words(600)
    out = chunk(build(("paragraph", text, None, None)), **META)
    kids = children(out)
    assert [c.token_count for c in kids] == [512, 88]
    assert kids[0].text + " " + kids[1].text == text


def test_merge_worked_example():
    els = build(
        ("heading", "5 Requirements", 3, "5"),
        ("paragraph", words(45, "p"), None, None),
        ("paragraph", words(22, "c"), 4, "5.1"),
        ("list_item", words(10, "a"), 8, "(a)"),
        ("list_item", words(10, "b"), 8, "(b)"),
    )
    out = chunk(els, **META)
    kids = children(out)
    assert len(kids) == 1
    assert kids[0].token_count == 87
    assert kids[0].element_ordinals == [1, 2, 3, 4]
    assert kids[0].section_path == ["5 Requirements"]  # the first piece's path
    assert kids[0].text == canonical_text(els)[len("5 Requirements\n") :]


def test_merge_refused_over_512():
    small_first = chunk(build(("paragraph", words(40), None, None), ("paragraph", words(480, "x"), None, None)), **META)
    assert [c.token_count for c in children(small_first)] == [40, 480]
    small_last = chunk(build(("paragraph", words(480, "x"), None, None), ("paragraph", words(40), None, None)), **META)
    assert [c.token_count for c in children(small_last)] == [480, 40]


def test_only_child_left_as_is():
    out = chunk(build(("paragraph", words(5), None, None)), **META)
    assert [c.token_count for c in children(out)] == [5]


def test_parent_cut_above_2000_tokens():
    els = build(("heading", "Big Section", 3, "9"), *[("paragraph", words(400, f"p{n}x"), None, None) for n in range(6)])
    out = chunk(els, **META)
    canonical = canonical_text(els)
    assert [c.parent_key is None for c in out] == [True, False, False, False, False, True, False, False]
    p0, p1 = parents(out)
    assert p0.character_start == 0  # the first part starts at the heading
    assert p0.text == canonical[: out[4].character_end]
    assert p1.character_start == out[6].character_start  # later parts start at their first child
    assert p1.character_end == len(canonical)
    assert all(c.token_count <= 2000 for c in (p0, p1))
    assert [c.parent_key for c in out[1:5]] == [0, 0, 0, 0]
    assert [c.parent_key for c in out[6:]] == [5, 5]
    assert [c.ordinal for c in out] == list(range(8)) == [c.key for c in out]
    assert p0.element_ordinals == [0, 1, 2, 3, 4]
    assert p1.section_path == p0.section_path == ["Big Section"]


def test_text_for_embedding_worked_example():
    els = build(
        ("heading", "5. Requirements", 3, "5"),
        ("paragraph", "5.2.1 A Fellow shall …", 5, "5.2.1"),
    )
    out = chunk(
        els,
        body_short_name="HKCP",
        source_title="HKCP_Guidelines_on_CME_CPD_2026-2028",
        declared_version="2026-2028",
        effective_from=None,
    )
    assert children(out)[0].text_for_embedding == (
        "HKCP | HKCP_Guidelines_on_CME_CPD_2026-2028 | 2026-2028 | effective n/a\n"
        "5. Requirements > 5.2.1\n\n5.2.1 A Fellow shall …"
    )
    no_body = chunk(els, body_short_name=None, source_title="T", declared_version="v", effective_from="2026-01-01")
    assert no_body[0].text_for_embedding.startswith("n/a | T | v | effective 2026-01-01\n5. Requirements\n\n")


def test_canonical_slice_invariant_and_qc():
    els = build(
        ("paragraph", "Preamble before any heading.", None, None),
        ("heading", "1 Scope", 3, "1", 1),
        ("paragraph", words(700, "s") + ". Tail.", 4, "1.1", 1),
        ("list_item", "(a) item.", 8, "(a)", 2),
        ("heading", "2 Fees", 3, "2", 2),
        ("paragraph", words(30, "f"), None, None, 3),
    )
    out = chunk(els, **META)
    canonical = canonical_text(els)
    for c in out:
        assert canonical[c.character_start : c.character_end] == c.text
        assert c.token_count == token_count(c.text)
    assert all(c.token_count <= 512 for c in children(out))
    assert out[0].section_path == []  # preamble section
    assert (out[-1].page_start, out[-1].page_end) == (3, 3)
    assert qc_chunks(out, canonical) == (True, None)


def test_qc_chunk_invariant_after_one_character_change():
    els = build(("heading", "1 Scope", 3, "1"), ("paragraph", words(80), None, None))
    out = chunk(els, **META)
    canonical = canonical_text(els)
    assert qc_chunks(out, canonical) == (True, None)
    bad = list(out)
    bad[1] = dataclasses.replace(out[1], text=out[1].text[:-1] + "X")
    assert qc_chunks(bad, canonical) == (False, "QC_CHUNK_INVARIANT")
    assert qc_chunks(parents(out), canonical) == (False, "QC_CHUNK_INVARIANT")  # no child


@pytest.mark.corpus
def test_corpus_pdfs_parse_and_chunk():
    entries = [m for m in json.loads(MANIFEST.read_text()) if m["file_type"] == "pdf"]
    present = [m for m in entries if (CORPUS / m["filename"]).is_file()]
    if not present:
        pytest.skip(f"no corpus PDF in {CORPUS}")
    assert len(present) == len(entries), "some corpus PDFs are missing: the card needs all of them"
    for m in present:
        result = parse_pdf((CORPUS / m["filename"]).read_bytes())
        ok, code, quality, qc_warnings = qc_parse(result)
        assert ok, (m["filename"], code)
        chunks = chunk(
            result.elements,
            body_short_name=m["body_short_name"],
            source_title=Path(m["filename"]).stem,
            declared_version=m["declared_version"] or "unversioned",
            effective_from=None,
        )
        assert qc_chunks(chunks, canonical_text(result.elements)) == (True, None), m["filename"]
        codes = sorted({w["code"] for w in result.warnings + qc_warnings})
        print(
            f"{m['filename']}: pages={result.page_count} elements={len(result.elements)} "
            f"headings={quality['heading_count']} parents={len(parents(chunks))} children={len(children(chunks))} "
            f"max_child_tokens={max(c.token_count for c in children(chunks))} warnings={codes}"
        )


# Ingest coverage (Ivan, 2026-12-11): every parsed character in a child chunk, or a manifest entry with a reason.
def test_coverage_full_document_has_no_gap_and_lists_headings_with_a_reason():
    els = build(("heading", "1 Scope", 1, "1"), ("paragraph", words(80), None, None),
                ("table", "Category | Points\nA4 Certificate course | 10", None, None))
    gaps, manifest = coverage(els, chunk(els, **META))
    assert gaps == []
    assert manifest == [{"ordinal": 0, "reason": "heading_in_section_path"}]


def test_coverage_finds_a_dropped_table_cell():
    els = build(("heading", "1 Fees", 1, "1"), ("table", "Category | Points\nA4 Certificate course | 10", None, None))
    out = chunk(els, **META)
    cut = [dataclasses.replace(c, character_end=c.character_end - 2) if c.parent_key is not None else c for c in out]
    assert coverage(els, cut) == ([1], [{"ordinal": 0, "reason": "heading_in_section_path"}])  # the "10" cell is lost


def test_coverage_a_heading_with_no_body_is_a_gap_not_a_skip():
    # The HKCP Guidelines 8 Exclusions pattern: back-to-back headings, so 8.1 is in no child and no section path.
    els = build(("heading", "8 Exclusions", 1, "8"), ("paragraph", words(20), None, None),
                ("heading", "8.1 Acting as Assessor", 2, "8.1"), ("heading", "8.2 Study", 2, "8.2"),
                ("paragraph", words(20), None, None))
    gaps, manifest = coverage(els, chunk(els, **META))
    assert gaps == [2]
    assert [m["ordinal"] for m in manifest] == [0, 3]


def test_a_known_gap_is_excused_only_for_its_own_file_page_text_and_occurrence(monkeypatch):
    import rag_api.chunkers.hierarchical as h
    els = build(("heading", "1 Fees", 1, "1"), ("paragraph", words(20), None, None), ("heading", "25 Points", 2, "25"),
                ("heading", "2 Other", 1, "2"), ("paragraph", words(20), None, None))
    out = chunk(els, **META)
    page = els[2].page
    monkeypatch.setattr(h, "KNOWN_GAPS", {("ab" * 32, page, "25 Points", 1): ("known_gap_coverage", "stage-5-signoff")})
    assert coverage(els, out, "ab" * 32)[0] == []
    assert {"ordinal": 2, "reason": "known_gap_coverage", "expires": "stage-5-signoff"} in coverage(els, out, "ab" * 32)[1]
    assert coverage(els, out, "cd" * 32)[0] == [2]  # another file
    assert coverage(els, out)[0] == [2]  # no file named
    monkeypatch.setattr(h, "KNOWN_GAPS", {("ab" * 32, page, "25 Points", 2): ("known_gap_coverage", "stage-5-signoff")})
    assert coverage(els, out, "ab" * 32)[0] == [2]  # another occurrence


def test_path_flags_flag_only_suspect_segments():
    els = build(("heading", "1 Award of", 1, "1"), ("paragraph", "Body " + words(20), None, None),
                ("heading", "2 Self-", 1, "2"), ("paragraph", "Body " + words(20), None, None),
                ("heading", "3 Ab", 1, "3"), ("paragraph", "Body " + words(20), None, None),
                ("heading", "4 " + words(10, "x"), 1, "4"), ("paragraph", "Body " + words(20), None, None),
                ("heading", "5 Fees", 1, "5"), ("paragraph", "lowercase " + words(20), None, None),
                ("heading", "6 Registry", 1, "6"), ("paragraph", "2.1", None, "2.1"), ("paragraph", "Body " + words(20), None, None))
    flags = {tuple(f["flags"]) for f in path_flags(els, chunk(els, **META))}
    assert flags == {("function_word_end",), ("hyphen_end",), ("short_fragment",), ("long",), ("next_lowercase",)}


def test_coverage_a_repeated_heading_text_cannot_excuse_another():
    # Dev review: "Notes" with no body must stay a gap even though a later "Notes" is in a section path.
    els = build(("heading", "Notes", 1, None), ("heading", "2 Fees", 1, "2"), ("paragraph", words(20), None, None),
                ("heading", "Notes", 2, None), ("paragraph", words(20), None, None))
    gaps, manifest = coverage(els, chunk(els, **META))
    assert gaps == [0]
    assert [m["ordinal"] for m in manifest] == [1, 3]


# Regression over the real corpus (gitignored; skipped like test_corpus_pdfs_parse_and_chunk when it is absent).
def corpus_children(filename: str):
    path = CORPUS / filename
    if not path.is_file():
        pytest.skip(f"no {filename} in {CORPUS}")
    els = parse_pdf(path.read_bytes()).elements
    return els, chunk(els, **META)


@pytest.mark.corpus
def test_dev_0017_clause_is_in_a_child_chunk():
    els, out = corpus_children("HKCP_Guidelines_on_CME_CPD_2026-2028.pdf")
    clause = " ".join(next(e.text for e in els if e.number == "6.1").split())  # HKCP Guidelines p5, clause 6.1
    assert hashlib.sha256(clause.encode()).hexdigest() == "f465248772cdbae01b31c121d6e84f17c7a2521b62d2ec801edc8b38e8f07dee"
    assert any(clause in " ".join(c.text.split()) for c in children(out))


# The 12 coverage losses found on 2026-12-11: rule B places the HKCP Guidelines 8.x exclusions in a chunk; the 10
# HKCP Operational page 8 cells are in the known gap register until Stage 5 sign-off. Pinned by text, not ordinal.
GUIDELINES, OPERATIONAL = "HKCP_Guidelines_on_CME_CPD_2026-2028.pdf", "HKCP_CME_Operational_guidelines_2026-2028.pdf"
HKAM = "HKAM_CME_CPD_Guidelines_2026-28.pdf"


def corpus_coverage(filename: str):
    path = CORPUS / filename
    els, out = corpus_children(filename)
    return els, coverage(els, out, hashlib.sha256(path.read_bytes()).hexdigest())


@pytest.mark.corpus
def test_rule_b_puts_the_exclusions_in_the_8_exclusions_chunk():
    els, _ = corpus_coverage(GUIDELINES)
    assert [e.number for e in els if e.element_type == "list_item" and (e.number or "").startswith("8.")] == \
        ["8.1", "8.2", "8.3", "8.4", "8.5", "8.8", "8.9", "8.10"]


def register(filename: str) -> dict:
    sha = hashlib.sha256((CORPUS / filename).read_bytes()).hexdigest()
    return {k[1:]: v for k, v in KNOWN_GAPS.items() if k[0] == sha}


@pytest.mark.corpus
@pytest.mark.parametrize(("filename", "reasons"), [
    (OPERATIONAL, ["known_gap_coverage"] * 5 + ["known_gap_unusable"] * 5), (HKAM, ["known_gap_unusable"])])
def test_the_register_matches_its_cells_10_operational_and_1_hkam(filename, reasons):
    els, (_, manifest) = corpus_coverage(filename)
    occ = occurrences(els)
    found = {(els[m["ordinal"]].page, els[m["ordinal"]].text, occ[m["ordinal"]]): (m["reason"], m["expires"])
             for m in manifest if m["reason"].startswith("known_gap")}
    assert found == register(filename)
    assert sorted(r for r, _ in found.values()) == reasons


@pytest.mark.corpus
@pytest.mark.parametrize(("filename", "cells"), [(OPERATIONAL, 10), (HKAM, 1)])
def test_no_child_chunk_spans_a_register_cell_so_recall_counts_each_as_a_miss(filename, cells):
    els, out = corpus_children(filename)
    starts = [sum(len(e.text) + 1 for e in els[:i]) for i in range(len(els))]
    occ = occurrences(els)
    keys = register(filename)
    hit = [i for i, e in enumerate(els) if (e.page, e.text, occ[i]) in keys]
    assert len(hit) == cells
    for o in hit:
        assert not any(c.character_start < starts[o] + len(els[o].text) and starts[o] < c.character_end
                       for c in out if c.parent_key is not None), o


@pytest.mark.xfail(strict=True, reason="expires at Stage 5 sign-off: remove this mark then")
def test_known_gaps_are_empty_at_stage_5_signoff():
    assert KNOWN_GAPS == {}


@pytest.mark.corpus
def test_the_four_corpus_pdfs_have_no_gap():
    for m in json.loads(MANIFEST.read_text()):
        if m["file_type"] == "pdf":
            assert corpus_coverage(m["filename"])[1][0] == [], m["filename"]

import dataclasses
import json
from pathlib import Path

import pytest

from rag_api.chunkers.hierarchical import (
    canonical_text,
    chunk,
    qc_chunks,
    section_paths,
    token_count,
)
from rag_api.parsers.pdf import Element, parse_pdf, qc_parse

REPO_ROOT = Path(__file__).resolve().parents[3]
CORPUS = REPO_ROOT / "scratch-demo" / "rag-corpus"
MANIFEST = Path(__file__).resolve().parents[1] / "evaluation" / "corpus_manifest.json"
META = dict(body_short_name="HKCP", source_title="T", declared_version="v1", effective_from=None)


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

"""Position check on the real HKCP form (private, so skipped without it) rendered by the pinned LibreOffice."""

import copy
import json
import tempfile
from pathlib import Path

import pytest

from rag_api.forms import e2e
from rag_api.forms.fill_docx import fill

HERE = Path(__file__).parents[1]
FORM = HERE / "forms-private" / "hkcp_cme_application_v1" / "HKCP_CME_Application_Form.docx"
CONTRACT_PATH = e2e.CONTRACTS / "hkcp_cme_application_v1.json"
SPAN = {"doc": "t", "loc": "t", "quote_start": 0, "quote_end": 1}
EMAIL = "events2@placeholder.example.invalid"  # wraps in its cell, and the row is the last on page 1: the cell carries on at the top of page 2

pytestmark = pytest.mark.skipif(not FORM.exists(), reason="the regulator's form stays out of the public repo")


@pytest.fixture(scope="module")
def world():
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        blank = e2e.render(FORM.read_bytes(), Path(d))
    if blank is None:
        pytest.skip("LibreOffice is not installed")
    return contract, FORM.read_bytes(), blank


def problems(world, dossier: dict, claims: dict[str, str] | None = None, contract: dict | None = None) -> list[str]:
    """Fill the dossier, render it, and check the render against `claims` (field -> value; default: what was written)."""
    base, master, blank = world
    contract = contract or base
    filled, report = fill(master, contract, {k: {"value": v, "span": SPAN} for k, v in dossier.items()}, "8")
    with tempfile.TemporaryDirectory() as d:
        pdf = e2e.render(filled, Path(d))
        shown = [{**r, "value": (claims or {}).get(r["field"], r["value"])} for r in report["filled"]] + [{"field": k, "value": v} for k, v in (claims or {}).items() if k not in {r["field"] for r in report["filled"]}]
        kinds = {f["id"]: f["kind"] for f in contract["fields"]}
        return e2e.render_problems(CONTRACT_PATH, base, blank, pdf, shown, kinds, Path(d))


def test_a_plain_fill_and_an_email_wrapped_across_the_page_break_pass(world):
    assert problems(world, {"title": "Alpha Meeting", "organizer": "Org Ltd", "contact.name": "Ann", "contact.tel": "0000 1111", "contact.fax": "0000 2222", "contact.email": "a@b.invalid"}) == []
    assert problems(world, {"contact.tel": "0000 1111", "contact.email": EMAIL}) == []  # the 'd' of the email sits on page 2 and counts as inside its own cell


def test_a_value_in_the_neighbouring_cell_fails(world):
    bad = problems(world, {"title": "Beta", "organizer": "Alpha"}, claims={"A01": "Alpha", "A02": "Beta"})
    assert any(b.startswith("A01:") for b in bad) and any(b.startswith("A02:") for b in bad)


def test_an_extra_line_that_pushes_a_row_down_fails(world):
    contract = copy.deepcopy(world[0])
    for f in contract["fields"]:
        f.pop("capacity", None)  # the capacity check would refuse this value before it reached the form
    bad = problems(world, {"learning_objectives": "one\ntwo\nthree\nfour", "contact.tel": "0000 1111"}, contract=contract)
    assert any("no longer at" in b for b in bad) and any("pixels changed outside" in b or "pages" in b for b in bad)


def test_a_dropped_value_fails(world):
    assert problems(world, {"title": "Alpha"}, claims={"A02": "Org Ltd"})[0].startswith("A02:")

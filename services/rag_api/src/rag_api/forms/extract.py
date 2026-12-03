"""Draft field maps from a template PDF (card B9-F2-A of docs/plans/2026-08-29-rag-execution-plan.md, R3.7).

No network, no model. Every field starts as attendee_entered, needs_citation, no condition: staff set the rest.
"""

import hashlib
import io
import logging
import re

import pypdf
from pydantic import TypeAdapter
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from pypdf.generic import DictionaryObject

from rag_api.forms.models import FieldMap, FieldSpec

RADIO, PUSHBUTTON, REQUIRED = 32768, 65536, 2
_TYPES = {"/Tx": "text", "/Sig": "signature"}
_SPECS = TypeAdapter(list[FieldSpec])
MAX_DEPTH = 50  # a parent chain longer than this is a loop in a hostile file
_BAD_FILE = (AttributeError, TypeError, ValueError, KeyError, RecursionError, PyPdfError)

logging.getLogger("pypdf").setLevel(logging.CRITICAL)  # pypdf logs raw parse noise; ExtractError carries the result


class ExtractError(Exception):
    """`code` is encrypted_pdf, unreadable_pdf or no_acroform_use_overlay."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _open(pdf_bytes: bytes) -> PdfReader:
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if reader.is_encrypted:
            raise ExtractError("encrypted_pdf")
        len(reader.pages)  # defensive: read the page tree here so a failure is unreadable_pdf (no probe file reached it; pypdf is lenient)
        return reader
    except ExtractError:
        raise
    except Exception as exc:  # pypdf raises its own errors and also ValueError, KeyError, RecursionError on bad files
        raise ExtractError("unreadable_pdf") from exc


def _inherited(widget: DictionaryObject, key: str):
    node, seen = widget, 0
    while node is not None and seen < MAX_DEPTH:
        if key in node:
            return node[key]
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
        seen += 1
    return None


def _name(widget: DictionaryObject) -> str:
    parts, node = [], widget
    for _ in range(MAX_DEPTH + 1):
        if node is None:
            return ".".join(reversed(parts))
        if "/T" in node:
            parts.append(str(node["/T"]))
        parent = node.get("/Parent")
        node = parent.get_object() if parent is not None else None
    raise ExtractError("unreadable_pdf")  # parent loop: any name built from it would never match the PDF


def _rect(widget: DictionaryObject) -> dict | None:
    try:
        x0, y0, x1, y1 = (float(v) for v in widget["/Rect"])
    except (KeyError, TypeError, ValueError):
        return None
    rect = {"x": min(x0, x1), "y": min(y0, y1), "w": abs(x1 - x0), "h": abs(y1 - y0)}
    return rect if rect["w"] > 0 and rect["h"] > 0 and rect["x"] >= 0 and rect["y"] >= 0 else None


def _key(name: str, emitted: int, taken: set[str]) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:60] or f"field_{emitted}"
    unique, n = key, 1
    while unique in taken:
        n += 1
        unique = f"{key}_{n}"
    return unique


def _map(pdf_bytes: bytes, filename: str, reader: PdfReader, method: str, tool: str, fields: list) -> FieldMap:
    return FieldMap(
        template_sha256=hashlib.sha256(pdf_bytes).hexdigest(),
        template_filename=filename,
        fill_method=method,
        page_count=len(reader.pages),
        extraction_tool_version=f"{tool}+pypdf-{pypdf.__version__}",
        value_registry_version="vr-1",
        fields=fields,
    )


def extract_acroform(pdf_bytes: bytes, filename: str) -> tuple[FieldMap, list[dict]]:
    reader = _open(pdf_bytes)
    fields, warnings, warned, names, keys = [], [], set(), set(), set()

    def warn(code: str, name: str) -> None:
        if (code, name) not in warned:
            warned.add((code, name))
            warnings.append({"code": code, "name": name})

    for number, page in enumerate(reader.pages, start=1):
        for annot in page.get("/Annots") or []:
            try:
                widget = annot.get_object()
                if widget.get("/Subtype") != "/Widget":
                    continue
                name, ft, flags = _name(widget), _inherited(widget, "/FT"), int(_inherited(widget, "/Ff") or 0)
                tip = str(_inherited(widget, "/TU") or "").strip()
                rect = _rect(widget)
            except _BAD_FILE as exc:  # a hostile or damaged file must give an ExtractError, never a traceback
                raise ExtractError("unreadable_pdf") from exc
            if not name.strip() or ft is None:
                warn("unsupported_field", name)
                continue
            if ft == "/Btn":
                kind = None if flags & (RADIO | PUSHBUTTON) else "checkbox"
            else:
                kind = _TYPES.get(str(ft))
            if kind is None:
                warn("unsupported_field", name)
                continue
            if name in names:
                warn("repeated_widget", name)
                continue
            names.add(name)
            if rect is None:
                warn("no_rect", name)
            key = _key(name, len(fields) + 1, keys)
            keys.add(key)
            fields.append(FieldSpec(
                field_key=key, pdf_field_name=name, page=number, rect=rect, label_text=tip or name,
                field_type=kind, required=bool(flags & REQUIRED), condition=None,
                value_source="attendee_entered", needs_citation=True,
            ))
    if not fields:
        raise ExtractError("no_acroform_use_overlay")
    return _map(pdf_bytes, filename, reader, "acroform", "forms-extract-v1", fields), warnings


def build_overlay_map(pdf_bytes: bytes, filename: str, spec_json: str) -> tuple[FieldMap, list]:
    """spec_json is a JSON list of FieldSpec objects. Raises ExtractError or pydantic ValidationError."""
    reader = _open(pdf_bytes)
    fields = _SPECS.validate_json(spec_json)
    return _map(pdf_bytes, filename, reader, "overlay", "forms-overlay-v1", fields), []

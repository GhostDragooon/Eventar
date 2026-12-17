"""Fill a DOCX master in place from a contract and a dossier (Stage 4a). Offline build step: fills, never generates.

Only `word/document.xml` changes; every other zip entry is copied byte for byte. A value is written only when the dossier
holds it with a source span (or, for `rule_derived`, when the calculation inputs do); anything else stays blank and is
flagged for the organiser. `organiser_only` fields are never touched. Output is deterministic: same inputs, same bytes."""

from __future__ import annotations

import io
import re
import zipfile
from copy import deepcopy
from decimal import ROUND_DOWN, Decimal

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
NS = {"w": W}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
CHECKED = {"Wingdings 2": "F052"}  # ponytail: assumed glyph of a checked box; not render-checked (no renderer pinned yet)
BLANK = re.compile(r"_{3,}")


def _q(tag: str) -> str:
    return f"{{{W}}}{tag}"


def _run(text: str, like) -> etree._Element:
    """A new run with the formatting of `like` (a run), holding `text`."""
    r = etree.Element(_q("r"))
    rpr = like.find(_q("rPr")) if like is not None else None
    if rpr is not None:
        r.append(deepcopy(rpr))
    t = etree.SubElement(r, _q("t"))
    t.text = text
    t.set(XML_SPACE, "preserve")
    return r


def hours_text(minutes: int, cap: str | None) -> str:
    """Hours for `minutes`, at most `cap` (None = no cap; the cap comes from a versioned rule config), truncated to two decimals: "450" in, "7.50" out."""
    h = Decimal(minutes) / 60
    return str((h if cap is None else min(h, Decimal(cap))).quantize(Decimal("0.01"), ROUND_DOWN))


def hours(start: str, end: str, cap: str | None) -> str:
    """Rule-derived day hours: (end - start), "HH:MM" in, "7.50" out, with the cap of `hours_text`."""
    minutes = lambda s: int(s[:2]) * 60 + int(s[3:5])
    if not (re.fullmatch(r"\d\d:\d\d", start) and re.fullmatch(r"\d\d:\d\d", end)) or minutes(end) <= minutes(start):
        raise ValueError("start and end must be HH:MM with end after start")
    return hours_text(minutes(end) - minutes(start), cap)


def measure_lines(root, f: dict) -> int:
    """Lines the blank form gives a free-text field without growing its row: the blank paragraphs after the label for a list of lines, else 1.
    The contract's `capacity.lines` must equal this. One line more pushes every row below it down."""
    node = root.xpath(f["xpath"], namespaces=NS)[0]
    if f["value_type"] != "text_lines":
        return 1
    return sum(not "".join(p.itertext()).strip() for p in node.findall(".//w:p", NS))


def _value(f: dict, dossier: dict, cap: str | None) -> tuple[str | None, dict | None, str | None]:
    """(value, source, reason it is blank)."""
    cls = f["source_class"]
    if cls == "organiser_only":
        return None, None, "organiser_only"
    if cls == "rule_derived":
        keys = f["provenance"]["inputs"]
        if m := dossier.get(keys[0].removeprefix("event_dossier:").rpartition(".")[0] + ".minutes"):  # a record gives the minutes of the CME eligible sessions, which need not run from start to end
            return hours_text(int(m["value"]), cap), {"rule_clause": f["provenance"]["rule_clause"], "inputs": [m["span"]]}, None
        got = [dossier.get(k.removeprefix("event_dossier:")) for k in keys]
        if not all(g and g.get("span") for g in got):
            return None, None, "dossier_value_missing"
        try:
            return hours(got[0]["value"], got[1]["value"], cap), {"rule_clause": f["provenance"]["rule_clause"], "inputs": [g["span"] for g in got]}, None
        except ValueError:
            return None, None, "calculation_input_invalid"
    d = dossier.get(f["provenance"]["source"].removeprefix("event_dossier:"))
    if not d or not str(d.get("value") or "").strip():
        return None, None, "dossier_value_missing"
    if not d.get("span"):
        return None, None, "no_source_span"
    if f["options"] and d["value"] not in f["options"]:
        return None, None, "value_not_in_options"
    if not f.get("growable") and over_capacity(f, d["value"]):
        return None, None, f"over_capacity: {len(d['value'].split(chr(10)))} lines, capacity {f['capacity']['lines']}"  # never truncated: the organiser decides
    return d["value"], d["span"], None


def _write(f: dict, node, value: str, filled_blanks: dict) -> bool:
    """Write `value` into `node` by field kind. False when the node is not shaped as the contract says."""
    kind = f["kind"]
    paras = node.findall(".//w:p", NS) if node.tag == _q("tc") else [node]
    if kind == "text_in_cell":
        paras[0].append(_run(value, None))
    elif kind == "text_after_label" and f["value_type"] == "text_lines":
        blanks = [p for p in paras[1:] if not "".join(p.itertext()).strip()]
        spare = deepcopy(blanks[-1])  # an empty paragraph with the cell's own formatting, for lines beyond the blanks
        for i, line in enumerate(value.split("\n")):
            if i >= len(blanks):
                blanks.append(deepcopy(spare))
                blanks[-2].addnext(blanks[-1])
            blanks[i].append(_run(line, None))
    elif kind == "text_after_label":
        last = paras[-1].findall("w:r", NS)
        paras[-1].append(_run(" " + value if "".join(paras[-1].itertext()).endswith(":") else value, last[-1] if last else None))
    elif kind == "glyph_choice":
        syms = node.findall(".//w:sym", NS)
        labels = f["options"]
        if len(syms) != len(labels) or syms[0].get(_q("font")) not in CHECKED:
            return False
        syms[labels.index(value)].set(_q("char"), CHECKED[syms[0].get(_q("font"))])
    elif kind == "replace_blank":
        ts = [t for t in node.iter(_q("t")) if BLANK.search(t.text or "")]
        hits = [(t, m) for t in ts for m in BLANK.finditer(t.text)]
        i = (f["blank_index"] or 0) - filled_blanks.get(node, 0)  # blanks filled before this one are gone from the text
        if not 0 <= i < len(hits):
            return False
        t, m = hits[i]
        t.text = t.text[: m.start()] + value + t.text[m.end():]
        t.set(XML_SPACE, "preserve")
        filled_blanks[node] = filled_blanks.get(node, 0) + 1
    else:
        return False
    return True


def integrity(before: bytes, after: bytes, contract: dict) -> dict:
    """Did the fill touch only what it may? Zip entries other than the filled part byte for byte, and in the filled part only the
    contracted field nodes."""
    zb, za = zipfile.ZipFile(io.BytesIO(before)), zipfile.ZipFile(io.BytesIO(after))
    part = contract["xml_part"]

    def same(a, b, allowed):
        return a in allowed or (a.tag == b.tag and dict(a.attrib) == dict(b.attrib) and (a.text or "") == (b.text or "") and len(a) == len(b)
                                and all(same(x, y, allowed) for x, y in zip(a, b, strict=True)))

    a, b = etree.fromstring(zb.read(part)), etree.fromstring(za.read(part))
    allowed = {n for f in contract["fields"] for n in a.xpath(f["xpath"], namespaces=NS)}
    return {"parts_identical": all(zb.read(n) == za.read(n) for n in zb.namelist() if n != part and n in za.namelist()),
            "part_names_identical": [i.filename for i in zb.infolist()] == [i.filename for i in za.infolist()],
            "changed_only_in_fields": same(a, b, allowed)}


def over_capacity(f: dict, value: str) -> bool:
    return bool(f.get("capacity")) and len(value.split("\n")) > f["capacity"]["lines"]


def fill(master: bytes, contract: dict, dossier: dict, cap: str | None, refuse: dict[str, str] | None = None) -> tuple[bytes, dict]:
    """Returns (filled DOCX bytes, report {filled: [...], flags: [...]}). `dossier`: key -> {"value", "span"}. `refuse`: field -> reason, left blank and flagged."""
    zin = zipfile.ZipFile(io.BytesIO(master))
    root = etree.fromstring(zin.read(contract["xml_part"]))
    filled, flags, filled_blanks = [], [], {}
    for f in contract["fields"]:
        value, source, why = _value(f, dossier, cap)
        why = (refuse or {}).get(f["id"], why)
        if why is None and f["kind"] == "tick_bullet":
            why = "organiser_ticks"  # organiser ticks bullets (Ivan, 2026-12-13); never guess
        if why is None:
            nodes = root.xpath(f["xpath"], namespaces=NS)
            if len(nodes) != 1 or not _write(f, nodes[0], value, filled_blanks):
                why = "location_mismatch"
        if why:
            flags.append({"field": f["id"], "reason": why, "optional": f["optional"]})
        else:
            filled.append({"field": f["id"], "value": value, "source_class": f["source_class"], "source": source})
    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zout:
        for info in zin.infolist():
            zout.writestr(info, xml if info.filename == contract["xml_part"] else zin.read(info.filename), info.compress_type)
    return out.getvalue(), {"filled": filled, "flags": flags}

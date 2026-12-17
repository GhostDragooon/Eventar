"""Render check by position (Gate 3). A text match cannot tell a value in the wrong cell from one in the right cell, and cannot see a row that moved.
The blank form's render gives each contract field the rectangle it may fill and the table's rows (`build_map`, stored beside the contract with a hash of the
blank render). A filled render passes when (1) the table has the blank's rows at the blank's heights, so nothing moved, except that one row holding a growable
field written over its capacity may grow and then every row below it on its page moves down by that one measured offset; (2) every filled value sits wholly
inside its own cell, a cell split over a page break being one region; (3) outside those cells the filled page differs from the blank page by at most
TOLERANCE_PX pixels, the blank aligned by the measured growth and by the measured shift under rows carried onto the next page. Table cells come from the
ruling-line detector the table gate uses (`route.LINES`); fields of one paragraph share its line band. Rows are told apart by the tops of their cells."""

import hashlib
import io
import re
import zipfile
from pathlib import Path

import numpy as np
import pdfplumber
import pypdfium2 as pdfium
from lxml import etree
from PIL import Image

from rag_api.forms.fill_docx import NS
from rag_api.parsers.route import LINES, TOP_FRACTION

DPI = 150
TOLERANCE_PX = 40  # changed pixels allowed per page outside the masks: anti-aliasing at a shifted edge, never a character
PAD = 1.0  # points round a rectangle: a ruling line sits on the cell edge
alnum = lambda t: re.sub(r"[\W_]+", "", t)
near = lambda a, b, tol=0.6: abs(a - b) <= tol
inside = lambda x, y, b: b[0] - PAD <= x <= b[2] + PAD and b[1] - PAD <= y <= b[3] + PAD


def raster(pdf: bytes) -> list[np.ndarray]:
    return [np.asarray(p.render(scale=DPI / 72).to_pil().convert("L")) for p in pdfium.PdfDocument(pdf)]


def raster_hash(pdf: bytes) -> str:
    return hashlib.sha256(b"".join(a.tobytes() for a in raster(pdf))).hexdigest()


def grid(pdf) -> list[dict]:
    """The table rows of the render in page order: {page, top, bottom, x: [left, right], cells}. A row starts at a distinct top of cells; a cell merged down
    from above belongs to the row where it starts; a row ends where the next begins, the last at the table's bottom."""
    rows = []
    for pg in pdf.pages:
        for t in pg.find_tables(LINES):
            cells = [c for r in t.rows for c in r.cells if c]
            tops = []
            for v in sorted(c[1] for c in cells):
                if not tops or v - tops[-1] > 0.6:
                    tops.append(v)
            for i, top in enumerate(tops):
                rows.append({"page": pg.page_number, "top": round(top, 1), "bottom": round(tops[i + 1] if i + 1 < len(tops) else t.bbox[3], 1),
                             "x": [round(t.bbox[0], 1), round(t.bbox[2], 1)], "cells": [list(c) for c in cells if near(c[1], top)]})
    return rows


def build_map(master: bytes, contract: dict, blank_pdf: bytes) -> dict:
    """{"rows": [...], "regions": {field: {page, bbox, kind, row}}} from the blank render. A table field takes its cell by the cell's place in the table grid,
    proven by the cell's text; any other field takes the line band of its paragraph, found by the paragraph's text. Raises when a field cannot be placed."""
    root = etree.fromstring(zipfile.ZipFile(io.BytesIO(master)).read(contract["xml_part"]))
    regions = {}
    with pdfplumber.open(io.BytesIO(blank_pdf)) as pdf:
        rows = grid(pdf)
        tables = [(pg.page_number, t) for pg in pdf.pages for t in pg.find_tables(LINES)]
        lines = [(pg.page_number, ln) for pg in pdf.pages for ln in pg.extract_text_lines()]
        edge = {pg.page_number: (min(ln["x0"] for ln in pg.extract_text_lines()), max(ln["x1"] for ln in pg.extract_text_lines())) for pg in pdf.pages}
        for f in (f for f in contract["fields"] if (f["source_class"] != "organiser_only" or f.get("anchor")) and f["kind"] != "tick_bullet"):  # fields the engine may write, and the anchors
            node = root.xpath(f["xpath"], namespaces=NS)[0]
            want = alnum("".join(node.itertext()))
            if node.tag.endswith("}tc"):
                tr = node.getparent()
                trs = tr.getparent().findall("w:tr", NS)
                page, table = next((p, t) for p, t in tables if len(t.rows) == len(trs))
                widths = [int(g.get(f"{{{NS['w']}}}w")) for g in tr.getparent().find("w:tblGrid", NS)]
                col = 0  # the cell's x-centre from the table grid: the PDF may draw several cells as one where it has no ruling line between them
                for tc in tr.findall("w:tc", NS):
                    span = tc.find("w:tcPr/w:gridSpan", NS)
                    n = int(span.get(f"{{{NS['w']}}}val")) if span is not None else 1
                    if tc is node:
                        cx = table.bbox[0] + (sum(widths[:col]) + sum(widths[col:col + n]) / 2) * (table.bbox[2] - table.bbox[0]) / sum(widths)
                    col += n
                box = next(b for b in table.rows[trs.index(tr)].cells if b and b[0] <= cx <= b[2])
                got = alnum(pdf.pages[page - 1].crop(box).extract_text() or "")
                if want not in got:
                    raise ValueError(f"{f['id']}: the cell reads {got!r}, the form says {want!r}")
                row = next(i for i, r in enumerate(rows) if r["page"] == page and any(near(c[1], box[1]) and near(c[0], box[0]) for c in r["cells"]))
                regions[f["id"]] = {"page": page, "bbox": [round(v, 1) for v in box], "kind": "cell", "row": row}
                continue
            hits = []
            for i, (page, first) in enumerate(lines):
                acc, j = "", i
                while j < len(lines) and lines[j][0] == page and want.startswith(acc + alnum(lines[j][1]["text"])) and len(acc) < len(want):
                    acc += alnum(lines[j][1]["text"])
                    j += 1
                if acc == want and j > i:
                    hits.append((page, first["top"], lines[j - 1][1]["bottom"]))
            if len(hits) != 1:
                raise ValueError(f"{f['id']}: its paragraph is found {len(hits)} times in the blank render")
            page, top, bottom = hits[0]
            regions[f["id"]] = {"page": page, "bbox": [round(edge[page][0], 1), round(top, 1), round(edge[page][1], 1), round(bottom, 1)], "kind": "band", **({"anchor": True} if f.get("anchor") else {})}
    line_tops = {p: [round(ln["top"], 1) for pg, ln in lines if pg == p] for p in edge}
    return {"contract_version": contract["contract_version"], "dpi": DPI, "blank_raster_sha256": raster_hash(blank_pdf), "line_tops": line_tops,
            "rows": [{k: r[k] for k in ("page", "top", "bottom", "x")} for r in rows], "regions": regions}


def locate(filled_pdf: bytes, cellmap: dict, ids: list[str], grow_ok: set[str]) -> dict:
    """The filled render read against the blank's map: {rects {field: [(page, bbox)]}, rows {field: (page, bbox)}, shifts {page: (top, dy)}, growth, gone, bad}.
    Rows pair by order (one extra row at a page break is the continuation of the row above it). A row's height must be the blank's (the last row may be taller: nothing in the table is under it); a row holding a field in
    `grow_ok` may be taller, once, and every row under it on its page must then sit lower by exactly that. A page that opens with rows carried over is shifted by
    the distance its first line under them moved."""
    geo = {"rects": {}, "rows": {}, "shifts": {}, "growth": None, "gone": {}, "bad": []}
    br, bad = cellmap["rows"], geo["bad"]
    with pdfplumber.open(io.BytesIO(filled_pdf)) as pdf:
        fr = grid(pdf)
        split = None
        if len(fr) == len(br) + 1:
            split = next((i for i in range(1, len(fr)) if fr[i]["page"] != fr[i - 1]["page"]), None)
        if len(fr) != len(br) + (split is not None):
            bad.append(f"the table has {len(fr)} rows, the blank form's has {len(br)}")
            return geo
        fi = lambda i: i if split is None or i < split else i + 1
        for p in range(2, len(pdf.pages) + 1):
            mine = [r for r in fr if r["page"] == p]
            if mine and mine[0]["top"] < pdf.pages[p - 1].height * TOP_FRACTION:
                below = [ln["top"] for ln in pdf.pages[p - 1].extract_text_lines() if ln["top"] >= mine[-1]["bottom"] - 0.6]
                was = [v for v in cellmap["line_tops"][str(p)] if v >= mine[0]["top"] - 0.6]
                if below and was:
                    geo["shifts"][p] = (mine[0]["top"], min(below) - min(was))  # the first line under the carried rows against the first blank line from their top
        grow_rows = {cellmap["regions"][f]["row"] for f in grow_ok if f in cellmap["regions"]}
        growth = None
        for i, b in enumerate(br):
            f = fr[fi(i)]
            if split is not None and i == split - 1:
                continue  # the row that carries on over the break: its bottom part is another row
            hb, hf = b["bottom"] - b["top"], f["bottom"] - f["top"]
            if not near(hb, hf):
                if i in grow_rows and hf > hb and growth is None:
                    growth = {"i": i, "page": f["page"], "dy": hf - hb}
                elif i == len(br) - 1 and hf > hb:
                    pass  # the last row may take a wrapped line: no row of the table is under it to move
                else:
                    bad.append(f"the row at {b['top']} on page {b['page']} is {hf:.1f}pt high, the blank form's is {hb:.1f}pt")
            if f["page"] != b["page"]:
                geo["gone"].setdefault(b["page"], []).append((b["top"], b["bottom"]))
        for i, b in enumerate(br):
            f = fr[fi(i)]
            if f["page"] == b["page"] and not (split is not None and i == split - 1) and not near(f["top"] - b["top"], growth["dy"] if growth and i > growth["i"] and b["page"] == growth["page"] else 0):
                bad.append(f"the row at {b['top']} on page {b['page']} moved by {f['top'] - b['top']:.1f}pt" + (f", the growth is {growth['dy']:.1f}pt" if growth else ""))
        for pg in geo["gone"]:  # a label cell merged down over the break is cut there: the last row above the break is the break itself
            r = [x for x in fr if x["page"] == pg][-1]
            geo["rows"][f"break{pg}"] = (pg, [r["x"][0], r["top"], r["x"][1], r["bottom"]])
        if growth:
            geo["growth"] = {"page": growth["page"], "y_from": br[growth["i"]]["bottom"], "dy": growth["dy"]}
        for fid in ids:
            r = cellmap["regions"][fid]
            page, (x0, top, x1, bottom) = r["page"], r["bbox"]
            if r["kind"] == "band":
                dy = geo["shifts"].get(page, (0, 0))[1]
                box = [x0, top + dy, x1, bottom + dy]
                geo["rects"][fid] = [(page, box)]
                if r.get("anchor") and not any(inside((c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2, box) for c in pdf.pages[page - 1].chars):
                    bad.append(f"{fid}: it has left page {page}")
                continue
            i = r["row"]
            row = fr[fi(i)]
            cell = next((c for c in row["cells"] if near(c[0], x0) and near(c[2], x1)), None)
            if cell is None:
                bad.append(f"{fid}: its cell is not in the row it was in")
                continue
            geo["rects"][fid] = [(row["page"], cell)]
            geo["rows"][fid] = (row["page"], [row["x"][0], row["top"], row["x"][1], row["bottom"]])
            if split is not None and i == split - 1:  # the cell carries on in the same columns on the next page
                geo["rects"][fid] += [(fr[split]["page"], c) for c in fr[split]["cells"] if near(c[0], x0) and near(c[2], x1)]
                geo["rows"][fid + "+"] = (fr[split]["page"], [fr[split]["x"][0], fr[split]["top"], fr[split]["x"][1], fr[split]["bottom"]])
    return geo


def placement_problems(filled_pdf: bytes, rects: dict, values: dict[str, str]) -> list[str]:
    """Fields whose value is not wholly inside their own rectangles."""
    bad = []
    with pdfplumber.open(io.BytesIO(filled_pdf)) as pdf:
        for fid, value in values.items():
            chars = sorted(((p, round(c["top"]), c["x0"], c["text"]) for p, b in rects.get(fid, []) for c in pdf.pages[p - 1].chars
                            if inside((c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2, b)), key=lambda c: c[:3])
            if alnum(value) not in alnum("".join(c[3] for c in chars)):
                bad.append(f"{fid}: {value.splitlines()[0][:40]!r} is not inside its own cell")
    return bad


def _blur(a: np.ndarray) -> np.ndarray:
    return (np.roll(a, 1, axis=0).astype(int) + a + np.roll(a, -1, axis=0)) // 3


def _shift(a: np.ndarray, y: float, dy: float, k: float) -> np.ndarray:
    """The page with everything from `y` points down moved down by `dy` points; what falls off the bottom is lost."""
    cut, n = int(y * k), round(dy * k)
    return np.concatenate([a[:cut], np.full((n, a.shape[1]), 255, a.dtype), a[cut:a.shape[0] - n]]) if n > 0 else a


def diff_problems(blank_pdf: bytes, filled_pdf: bytes, geo: dict, out: Path | None = None) -> list[str]:
    """Pages where more than TOLERANCE_PX pixels outside the masks differ from the blank page after it is aligned: rows carried to the next page cleared,
    growth applied, the shift under carried rows applied. Masks: each filled field's rectangles and row, and the carried rows. A diff image per page goes to `out`."""
    k, bad = DPI / 72, []
    for n, (a, b) in enumerate(zip(raster(blank_pdf), raster(filled_pdf), strict=False), 1):
        mask = np.zeros(a.shape, bool)
        boxes = [bx for r in geo["rects"].values() for p, bx in r if p == n] + [bx for p, bx in geo["rows"].values() if p == n]
        for y0, y1 in geo["gone"].get(n, []):
            a = a.copy()
            a[int((y0 + 1) * k):int((y1 + 1) * k) + 1] = 255  # from just under the row's top border: that line is also the border of the row above, which stays
        if (g := geo["growth"]) and g["page"] == n:
            a = _shift(a, g["y_from"], g["dy"], k)
        if n in geo["shifts"]:
            top, dy = geo["shifts"][n]
            boxes.append([0, top, a.shape[1] / k, top + dy])
            a = _shift(a, top, dy, k)
        for x0, t, x1, bt in boxes:
            mask[max(0, int((t - PAD) * k)):int((bt + PAD) * k) + 1, max(0, int((x0 - PAD) * k)):int((x1 + PAD) * k) + 1] = True
        changed = ~mask  # a line the renderer put a fraction of a pixel off is not a change: both pages are blurred over 3 rows, and a pixel counts only if it differs at offsets 0, 1 and -1
        sa, sb = _blur(a), _blur(b)
        for r in (0, 1, -1):
            changed &= np.abs(np.roll(sa, r, axis=0) - sb) > 48
        if out is not None:
            img = np.stack([b] * 3, axis=-1).copy()
            img[mask] = (img[mask] * 0.6 + np.array([140, 170, 255]) * 0.4).astype(np.uint8)
            img[changed] = (255, 0, 0)
            Image.fromarray(img).save(out / f"render-diff-p{n}.png")
        if changed.sum() > TOLERANCE_PX:
            bad.append(f"page {n}: {int(changed.sum())} pixels changed outside the fields (tolerance {TOLERANCE_PX})")
    return bad


if __name__ == "__main__":  # python -m rag_api.forms.placement <contract.json> <blank form.docx> <blank render.pdf> [<cellmap out>]: writes <contract_version>.cellmap.json beside the contract
    import json
    import sys

    contract_path, form, pdf = (Path(a) for a in sys.argv[1:4])
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    target = Path(sys.argv[4]) if len(sys.argv) > 4 else contract_path.with_name(f"{contract['contract_version']}.cellmap.json")
    target.write_text(json.dumps(build_map(form.read_bytes(), contract, pdf.read_bytes()), indent=1) + "\n", encoding="utf-8")
    print(target)

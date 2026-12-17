"""Render check by position (Gate 3). A text match cannot tell a value in the wrong cell from one in the right cell, and cannot see a row that moved.
The blank form's render gives each contract field the rectangle it may fill (`build_map`, stored beside the contract with a hash of the blank render).
A filled render passes when (1) every filled value sits wholly inside its own rectangle, a table cell split over a page break being one region
(`placement_problems`), and (2) outside those rectangles the filled page differs from the blank page by at most TOLERANCE_PX pixels (`diff_problems`),
the page under a split-cell continuation being compared after the distance its content moved. Table cells come from the ruling-line detector the table
gate uses (`route.LINES`); fields of one paragraph share its line band. A row that grows moves everything under it, and that fails."""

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
from rag_api.parsers.route import EDGE_TOL, LINES, TOP_FRACTION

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


def build_map(master: bytes, contract: dict, blank_pdf: bytes) -> dict:
    """{"regions": {field: {"page", "bbox", "kind"}}} from the blank render. A table field takes its cell by row and cell order, proven by the cell's text;
    any other field takes the line band of its paragraph, found by the paragraph's text. Raises when a field cannot be placed uniquely."""
    root = etree.fromstring(zipfile.ZipFile(io.BytesIO(master)).read(contract["xml_part"]))
    regions = {}
    with pdfplumber.open(io.BytesIO(blank_pdf)) as pdf:
        tables = [(pg.page_number, t) for pg in pdf.pages for t in pg.find_tables(LINES)]
        lines = [(pg.page_number, ln) for pg in pdf.pages for ln in pg.extract_text_lines()]
        edge = {pg.page_number: (min(ln["x0"] for ln in pg.extract_text_lines()), max(ln["x1"] for ln in pg.extract_text_lines())) for pg in pdf.pages}
        for f in (f for f in contract["fields"] if f["source_class"] != "organiser_only" and f["kind"] != "tick_bullet"):  # the fields the engine may write
            node = root.xpath(f["xpath"], namespaces=NS)[0]
            want = alnum("".join(node.itertext()))
            if node.tag.endswith("}tc"):
                tr = node.getparent()
                rows = tr.getparent().findall("w:tr", NS)
                page, table = next((p, t) for p, t in tables if len(t.rows) == len(rows))
                widths = [int(g.get(f"{{{NS['w']}}}w")) for g in tr.getparent().find("w:tblGrid", NS)]
                k0, k1 = table.bbox[0], table.bbox[2]
                col = 0  # the cell's x-centre from the table grid: the PDF may draw several cells as one where it has no ruling line between them
                for tc in tr.findall("w:tc", NS):
                    span = tc.find("w:tcPr/w:gridSpan", NS)
                    n = int(span.get(f"{{{NS['w']}}}val")) if span is not None else 1
                    if tc is node:
                        cx = k0 + (sum(widths[:col]) + sum(widths[col:col + n]) / 2) * (k1 - k0) / sum(widths)
                    col += n
                box = next(b for b in table.rows[rows.index(tr)].cells if b and b[0] <= cx <= b[2])
                got = alnum(pdf.pages[page - 1].crop(box).extract_text() or "")
                if want not in got:
                    raise ValueError(f"{f['id']}: the cell reads {got!r}, the form says {want!r}")
                regions[f["id"]] = {"page": page, "bbox": [round(v, 1) for v in box], "kind": "cell"}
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
            regions[f["id"]] = {"page": page, "bbox": [round(edge[page][0], 1), round(top, 1), round(edge[page][1], 1), round(bottom, 1)], "kind": "band"}
    line_tops = {p: [round(ln["top"], 1) for pg, ln in lines if pg == p] for p in edge}
    return {"contract_version": contract["contract_version"], "dpi": DPI, "blank_raster_sha256": raster_hash(blank_pdf), "line_tops": line_tops, "regions": regions}


def locate(filled_pdf: bytes, cellmap: dict, ids: list[str]) -> tuple[dict, dict, list[str], dict]:
    """(rectangles {field: [(page, bbox)]}, shifts {page: (top, how far the page content moved down)}, problems, rows {field: row bbox}) in the filled render. A cell is found by its top
    and sides (its bottom may have grown). A cell in the last row of a table whose next page opens with a table of the same columns continues there; the
    page under that continuation is shifted by the distance measured. A band is expected where the blank had it, plus its page's shift."""
    out, shifts, bad, rows = {}, {}, [], {}
    with pdfplumber.open(io.BytesIO(filled_pdf)) as pdf:
        tabs = {pg.page_number: pg.find_tables(LINES) for pg in pdf.pages}
        for page, ts in tabs.items():
            prev = tabs.get(page - 1, [])
            for t in ts:
                if prev and t.bbox[1] < pdf.pages[page - 1].height * TOP_FRACTION and any(near(t.bbox[0], p.bbox[0], EDGE_TOL) and near(t.bbox[2], p.bbox[2], EDGE_TOL) for p in prev):
                    below = [ln["top"] for ln in pdf.pages[page - 1].extract_text_lines() if ln["top"] >= t.bbox[3] - 0.6]
                    was = [v for v in cellmap["line_tops"][str(page)] if v >= t.bbox[1] - 0.6]
                    shifts[page] = (t.bbox[1], min(below) - min(was))  # the first line under the continuation against the first blank line from its top
        for fid in ids:
            r = cellmap["regions"][fid]
            page, (x0, top, x1, bottom) = r["page"], r["bbox"]
            if r["kind"] == "band":
                dy = shifts.get(page, (0, 0))[1]
                out[fid] = [(page, [x0, top + dy, x1, bottom + dy])]
                continue
            hit = next(((t, row, b) for t in tabs[page] for row in t.rows for b in row.cells if b and near(b[1], top) and near(b[0], x0) and near(b[2], x1)), None)
            if hit is None:
                bad.append(f"{fid}: its cell is no longer at {r['bbox']} on page {page}")
                continue
            t, row, b = hit
            out[fid], rows[fid] = [(page, list(b))], (page, [t.bbox[0], row.bbox[1], t.bbox[2], row.bbox[3]])  # the whole row: a cell merged down from above grows with it
            if near(b[3], t.bbox[3], 2) and page + 1 in shifts:  # last row: the next page's opening table carries on the same columns
                out[fid] += [(page + 1, list(c)) for nt in tabs[page + 1] for c in nt.rows[0].cells if c and near(c[0], x0, EDGE_TOL) and near(c[2], x1, EDGE_TOL)]
    return out, shifts, bad, rows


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


def diff_problems(blank_pdf: bytes, filled_pdf: bytes, rects: dict, shifts: dict, rows: dict, out: Path | None = None) -> list[str]:
    """Pages where more than TOLERANCE_PX pixels outside the masks differ from the blank page. Masks: each filled field's rectangles, the row each sits in,
    and a continuation's whole table. The blank page is moved down by the measured shift, under the continuation. A diff image per page goes to `out`."""
    k, bad = DPI / 72, []
    for n, (a, b) in enumerate(zip(raster(blank_pdf), raster(filled_pdf), strict=False), 1):
        mask = np.zeros(a.shape, bool)
        boxes = [bx for r in rects.values() for p, bx in r if p == n] + [rw for p, rw in rows.values() if p == n]
        if n in shifts:
            top, height = shifts[n]
            boxes.append([0, top, a.shape[1] / k, top + height])
            cut, dy = int(top * k), round(height * k)
            a = np.concatenate([a[:cut], np.full((dy, a.shape[1]), 255, a.dtype), a[cut:a.shape[0] - dy]])
        for x0, t, x1, bt in boxes:
            mask[max(0, int((t - PAD) * k)):int((bt + PAD) * k) + 1, max(0, int((x0 - PAD) * k)):int((x1 + PAD) * k) + 1] = True
        changed = ~mask  # a line the renderer snapped 1 px up or down is not a change: a pixel counts only if it differs at every one of the three offsets
        for r in (0, 1, -1):
            changed &= np.abs(np.roll(a, r, axis=0).astype(int) - b.astype(int)) > 64
        if out is not None:
            img = np.stack([b] * 3, axis=-1).copy()
            img[mask] = (img[mask] * 0.6 + np.array([140, 170, 255]) * 0.4).astype(np.uint8)
            img[changed] = (255, 0, 0)
            Image.fromarray(img).save(out / f"render-diff-p{n}.png")
        if changed.sum() > TOLERANCE_PX:
            bad.append(f"page {n}: {int(changed.sum())} pixels changed outside the fields (tolerance {TOLERANCE_PX})")
    return bad


if __name__ == "__main__":  # python -m rag_api.forms.placement <contract.json> <blank form.docx> <blank render.pdf>: writes <contract_version>.cellmap.json beside the contract
    import json
    import sys

    contract_path, form, pdf = (Path(a) for a in sys.argv[1:4])
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    target = contract_path.with_name(f"{contract['contract_version']}.cellmap.json")
    target.write_text(json.dumps(build_map(form.read_bytes(), contract, pdf.read_bytes()), indent=1) + "\n", encoding="utf-8")
    print(target)

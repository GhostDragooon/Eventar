"""F8 and C6 comparison of two clean rooms, tune only (criteria Amendment 2). usage: f8_rooms.py <outA> <outB> <chunk_meta.json>
chunk_meta.json: [{name, doc, title, p0, p1}] for the child chunks, dumped from either room (names are content hash:ordinal, equal in both rooms).
raw: full rankings and returned top lists identical. amendment2: identical after each chunk is replaced by (document, pages, text hash), so identical text
from one document and page is one entry. Prints counts and, for each case that still differs, the document and pages of every chunk involved."""
import json, sys
from pathlib import Path

A, B, meta = Path(sys.argv[1]), Path(sys.argv[2]), json.load(open(sys.argv[3]))
M = {m["name"]: m for m in meta}
canon = lambda n: (M[n]["doc"], M[n]["p0"], M[n]["p1"], n.split(":")[0])
desc = lambda n: f'{M[n]["title"]} p{M[n]["p0"]}-{M[n]["p1"]} #{n.split(":")[1]} {n[:8]}'
ra, rb = (json.loads((d / "tune_results.json").read_text()) for d in (A, B))
sa, sb = (json.loads((d / "tune_scores.json").read_text()) for d in (A, B))
raw = a2 = 0; residue = {}
for c in sorted(ra):
    for kind, x, y in (("ranking", ra[c]["ranking"], rb[c]["ranking"]), ("top", sa[c]["top"], sb[c]["top"])):
        if x == y:
            continue
        raw += 1
        cx, cy = [canon(n) for n in x], [canon(n) for n in y]
        if cx != cy:
            a2 += 1
            at = [i for i, (p, q) in enumerate(zip(cx, cy)) if p != q] or [min(len(cx), len(cy))]
            residue[f"{c}:{kind}"] = {"positions": at[:5], "same_length": len(cx) == len(cy),
                                       "chunks": sorted({desc(n) for i in at[:5] for n in (x[i:i + 1] + y[i:i + 1])})}
decisions = sum((ra[c]["status"], ra[c]["reasons"]) != (rb[c]["status"], rb[c]["reasons"]) for c in ra)
print(json.dumps({"cases": len(ra), "raw_differences": raw, "after_amendment2": a2, "decision_differences": decisions, "residue": residue}, indent=1))

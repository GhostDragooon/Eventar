"""F8: same environment twice. usage: f8_compare.py <outA> <outB> [thr=2.85]. For tune: per case, max |score A - score B| over shared chunk ids, whether the
ranking/top ids/status are equal, and the distance of the top reranker score to the gate minimum next to the drift. Holdout: counts only (recorded, not analysed)."""
import json, sys
from pathlib import Path

A, B = Path(sys.argv[1]), Path(sys.argv[2]); thr = float(sys.argv[3]) if len(sys.argv) > 3 else 2.85
res = {}
for split in [s for s in ("tune", "holdout") if all((d / f"{s}_scores.json").exists() for d in (A, B))]:  # a tune-only run has no holdout files
    a, b = (json.loads((d / f"{split}_scores.json").read_text()) for d in (A, B)); ra, rb = (json.loads((d / f"{split}_results.json").read_text()) for d in (A, B))
    rows = {}
    for c in ra:
        sa, sb = a.get(c, {}).get("scores", {}), b.get(c, {}).get("scores", {}); shared = set(sa) & set(sb)
        d = max((abs(sa[k] - sb[k]) for k in shared), default=0.0); top = max(sa.values()) if sa else None
        rows[c] = {"max_abs_score_diff": d, "score_sets_equal": set(sa) == set(sb), "ranking_equal": ra[c] == rb[c], "top_ids_equal": a.get(c, {}).get("top") == b.get(c, {}).get("top"),
                   "top_score": top, "distance_to_min": None if top is None else abs(top - thr)}
    drift = {c: r for c, r in rows.items() if r["max_abs_score_diff"] > 0 or not r["score_sets_equal"]}
    res[split] = {"cases": len(rows), "scores_differ": len(drift), "ranking_differs": sum(not r["ranking_equal"] for r in rows.values()), "top_ids_differ": sum(not r["top_ids_equal"] for r in rows.values()),
                  "max_drift": max((r["max_abs_score_diff"] for r in rows.values()), default=0)}
    if split == "tune": res["tune_drifted_cases"] = {c: {k: (round(v, 6) if isinstance(v, float) else v) for k, v in r.items()} for c, r in sorted(drift.items())}
print(json.dumps(res, indent=1))

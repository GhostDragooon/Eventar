"""Build tune baseline v2 from a clean-room tune run and print its figures (original freeze unrecoverable, see REPORT).
usage: baseline_v2.py <out_dir> <baseline_dir>   Reads <out_dir>/tune_results.json and tune_scores.json plus the private frozen cases (strata only);
writes <baseline_dir>/live_tune.json: per case status, reasons, ranking, raw scores (chunks named content hash:ordinal; no corpus text). Tune only."""
import hashlib, json, sys
from pathlib import Path

out, dest = Path(sys.argv[1]), Path(sys.argv[2])
res, sc = (json.loads((out / f).read_text()) for f in ("tune_results.json", "tune_scores.json"))
runs = {c: {"status": r["status"], "reasons": r["reasons"], "ranking": r["ranking"], "scores": sc[c]["scores"], "versions": sc[c]["versions"]} for c, r in sorted(res.items())}
dest.mkdir(parents=True, exist_ok=True)
(dest / "live_tune.json").write_text(json.dumps({"baseline": "v2", "threshold": "2.85", "runs": runs}, sort_keys=True, indent=1))
root = Path(__file__).resolve().parents[3]
stratum = {c["case_id"]: c["stratum"] for c in map(json.loads, open(root / "scratch-demo/rag-eval-v1/cases_v1_frozen.jsonl")) if c["split"] == "tune"}
ans = [c for c in runs if stratum[c] != "unanswerable"]; una = [c for c in runs if stratum[c] == "unanswerable"]
print(json.dumps({"cases": len(runs), "answerable_pass": f'{sum(runs[c]["status"] == "pass" for c in ans)}/{len(ans)}',
                  "unanswerable_false_pass": f'{sum(runs[c]["status"] == "pass" for c in una)}/{len(una)}',
                  "false_pass_ids": [c for c in una if runs[c]["status"] == "pass"],
                  "sha256": hashlib.sha256((dest / "live_tune.json").read_bytes()).hexdigest()}))

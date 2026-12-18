"""Recompute tune R@5, R@10 and MRR@10 from saved rankings (audit "claims", C5). Chunks are named `content_sha256hex:ordinal`, as in rankings.json.
usage: r5_mrr.py <rankings.json> [more rankings.json ...]    Needs the local stack up with the corpus ingested (psql on :54322); prints numbers only.
Scoring rules: services/rag_api/evaluation/passages.py. Never run on holdout."""
import json, statistics, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "services/rag_api/src"), str(ROOT / "services/rag_api")]
from evaluation import passages as P

Q = ("select coalesce(json_agg(json_build_object('name',encode(c.content_sha256,'hex')||':'||c.ordinal,'sha',encode(d.source_sha256,'hex'),'text',c.text,'loc',c.location,'sec',c.section_path)),'[]') "
     "from chunks c join document_versions dv on dv.active_chunk_set_id=c.chunk_set_id join documents d on d.id=dv.document_id where c.parent_chunk_id is not null")
rows = json.loads(subprocess.run(["psql", "postgresql://postgres:postgres@127.0.0.1:54322/postgres", "-At", "-c", Q], capture_output=True, text=True, check=True).stdout)
names = [r["name"] for r in rows]
assert len(names) == len(set(names)), "two child chunks share a name: the ranking cannot tell them apart"
CH = {r["name"]: P.chunk(r["sha"], r["text"], r["loc"], r["sec"]) for r in rows}
cases = [c for c in map(json.loads, open(ROOT / "scratch-demo/rag-eval-v1/cases_v1_frozen.jsonl")) if c["split"] == "tune" and c["stratum"] != "unanswerable"]
PS = {c["case_id"]: P.passages(c["anchors"], CH) for c in cases}
scored = [c["case_id"] for c in cases if PS[c["case_id"]]]


def rr(rank, ps):
    return next((1 / n for n, i in enumerate(rank[:10], 1) if any(p(i) for p in ps)), 0)


for f in sys.argv[1:]:
    ranks = json.load(open(f))["tune"]
    r5, r10, mrr = ([fn(ranks[c], PS[c]) for c in scored] for fn in (lambda r, p: P.recall_at(r, p, 5), lambda r, p: P.recall_at(r, p, 10), rr))
    print(json.dumps({"rankings": f, "tune_answerable": len(cases), "scored": len(scored), "lost": sorted(set(PS) - set(scored)),
                      "r5": round(statistics.mean(r5), 4), "r10": round(statistics.mean(r10), 4), "mrr10": round(statistics.mean(mrr), 4)}))

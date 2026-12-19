"""Ranking of every vector search function on the tune queries, chunks named content hash:ordinal (item 3). Run from services/rag_api in the uv
environment with PYTHONPATH=src and SUPABASE_URL, SUPABASE_ANON_KEY, RAG_STAFF_JWT set, after every index is built. usage: rank_all.py <out.json>"""
import json, os, subprocess, sys
from pathlib import Path

import httpx

from rag_api import embedders

ROOT = Path(__file__).resolve().parents[3]
PSQL = ["psql", "postgresql://postgres:postgres@127.0.0.1:54322/postgres", "-At", "-c"]
sql = lambda q: json.loads(subprocess.run(PSQL + [q], capture_output=True, text=True, check=True).stdout)
name = sql("select json_object_agg(id, encode(content_sha256,'hex')||':'||ordinal) from chunks")
indexes = sql("select json_agg(json_build_object('table',storage_table,'version',embedding_version) order by id) from embedding_indexes")
cases = [c for c in map(json.loads, open(ROOT / "scratch-demo/rag-eval-v1/cases_v1_frozen.jsonl")) if c["split"] == "tune"]


def fill(table: str, model) -> None:
    """A hier-v1 index holds nothing on this hier-v2 corpus (embed builds 0 chunks). To exercise its search function, this disposable database
    gets the index's own model's vectors of the current child chunks. Identical texts give identical vectors, so the tie break is exercised."""
    rows = sql("select json_agg(json_build_object('id',id,'text',text_for_embedding,'sha',content_sha256) order by text_for_embedding, content_sha256, ordinal) from chunks where parent_chunk_id is not null")
    vectors = model.embed_documents([r["text"] for r in rows])
    values = ",".join(f"('{r['id']}','[{','.join(map(repr, v))}]','{r['sha']}')" for r, v in zip(rows, vectors, strict=True))
    subprocess.run(PSQL[:-2] + ["-v", "ON_ERROR_STOP=1", "-f", "-"], input=f"insert into public.{table} (chunk_id, embedding, content_sha256) values {values};", capture_output=True, text=True, check=True)


headers = {"apikey": os.environ["SUPABASE_ANON_KEY"], "Authorization": "Bearer " + os.environ["RAG_STAFF_JWT"]}
out = {}
with httpx.Client(base_url=os.environ["SUPABASE_URL"], headers=headers, timeout=900) as cl:
    for ix in indexes:
        model = embedders.get(ix["version"])
        fn = "rag_vector_search_" + ix["table"].removeprefix("emb_")
        if not sql(f"select count(*) from public.{ix['table']}"):
            fill(ix["table"], model)
            print(fn, "filled: its index is pinned to hier-v1 and held no vectors")
        ranks = {}
        for c in cases:
            r = cl.post(f"/rest/v1/rpc/{fn}", json={"p_embedding": model.embed_query(c["query"]), "p_families": ["body_rule_source"], "p_limit": 100})
            r.raise_for_status()
            ranks[c["case_id"]] = [name[x["chunk_id"]] for x in r.json()]
        assert all(ranks.values()), f"{fn}: a query returned nothing"
        out[fn] = ranks
        print(fn, len(ranks), "queries,", min(map(len, ranks.values())), "to", max(map(len, ranks.values())), "rows")
Path(sys.argv[1]).write_text(json.dumps(out, sort_keys=True))

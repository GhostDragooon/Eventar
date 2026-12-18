"""Embedding command line (card B9-S4-B, plan R5.2 and R5.4 items 1-4, 14-16). Run from services/rag_api/:

    PYTHONPATH=src uv run --group embed python -m rag_api.worker.embed <fetch|build|check> --index <uuid> [--version <uuid>]

`fetch` is the only command that uses the network. Sign-in as for the forms command line (README, section Forms).

Exit 0 ok; 1 invalid input; 2 not signed in, not eventar_staff, or 42501; 3 other database error;
4 auth service unavailable; 5 wrong state (22023, 55000, P0002, or a refused index status); 6 reconciliation failed;
7 embedder unavailable or download failed; 8 index or version not found; 9 internal error.
Prints ids, counts and codes only, never chunk text or a token.
"""

import argparse
import json
import sys
from pathlib import Path

from rag_api.embedders import (
    MOCK_VERSION,
    PINNED_PROMPTS,
    EmbedderError,
    cached_config,
    get,
)
from rag_api.postgrest import PgError, send
from rag_api.worker.forms import Exit, Parser, session, uuid_arg

PAGE = 1000
IN_LIST = 100
INSERT_BATCH = 64
INSERT = {"Prefer": "return=minimal,resolution=ignore-duplicates"}
ROLE = "eventar_staff"
# Approved weight file per model (R5.4 item 16). The onnx/ weights that bge-m3, Arctic and e5 also ship are not approved.
WEIGHTS = {"BAAI/bge-m3": "pytorch_model.bin", "Qwen/Qwen3-Embedding-0.6B": "model.safetensors",
           "Snowflake/snowflake-arctic-embed-l-v2.0": "model.safetensors",
           "intfloat/multilingual-e5-large-instruct": "model.safetensors", "microsoft/harrier-oss-v1-0.6b": "model.safetensors"}
SMALL_FILES = ["*.json", "*.txt", "*.model", "1_Pooling/*"]
EXTRA_LIMIT = 100 * 1024 * 1024
INDEX_COLS = "id,name,model,embedding_version,chunk_version,storage_table,status"


class Db:
    """Keeps the SQLSTATE (R5.4 item 1): forms.Db discards it."""

    def __init__(self, client, actor: str):
        self.client, self.actor = client, actor

    def get(self, table: str, **params) -> list:
        return send(self.client, "GET", f"/rest/v1/{table}", params=params)

    def pages(self, table: str, order: str, **params) -> list:
        rows, offset = [], 0
        while True:
            page = self.get(table, order=order, limit=PAGE, offset=offset, **params)
            rows += page
            if len(page) < PAGE:
                return rows
            offset += PAGE

    def insert(self, table: str, rows: list) -> None:
        send(self.client, "POST", f"/rest/v1/{table}", json=rows, headers=INSERT)

    def set_status(self, index_id: str, status: str) -> None:
        send(self.client, "POST", "/rest/v1/rpc/rag_set_embedding_index_status",
             json={"p_index_id": index_id, "p_new_status": status, "p_actor": self.actor, "p_actor_role": ROLE})


def read_index(db: Db, index_id: str) -> dict:
    rows = db.get("embedding_indexes", id=f"eq.{index_id}", select=INDEX_COLS)
    if not rows:
        raise Exit(8, f"not found: no embedding index {index_id}")
    return rows[0]


def scope_versions(db: Db, version_id: str | None) -> list[dict]:
    if version_id:
        rows = db.get("document_versions", id=f"eq.{version_id}", select="id,active_chunk_set_id")
        if not rows:
            raise Exit(8, f"not found: no document version {version_id}")
        return rows
    return db.pages("document_versions", "id", active_chunk_set_id="not.is.null", select="id,active_chunk_set_id")


def scope_chunks(db: Db, index: dict, versions: list[dict], cols: str) -> list[dict]:
    """Child chunks of each version's active chunk set at the index's chunk_version, every family and state."""
    chunks = []
    for v in versions:
        if v["active_chunk_set_id"]:
            chunks += db.pages("chunks", "id", select=cols, chunk_set_id=f"eq.{v['active_chunk_set_id']}",
                               parent_chunk_id="not.is.null", chunk_version=f"eq.{index['chunk_version']}")
    return chunks


def stored(db: Db, index: dict, chunk_ids: list[str]) -> dict[str, str]:
    """chunk_id -> content_sha256 of the rows already in the index table, for these chunks only."""
    found = {}
    for i in range(0, len(chunk_ids), IN_LIST):
        ids = ",".join(chunk_ids[i:i + IN_LIST])
        for row in db.pages(index["storage_table"], "chunk_id", chunk_id=f"in.({ids})", select="chunk_id,content_sha256"):
            found[row["chunk_id"]] = row["content_sha256"]
    return found


def reconcile(db: Db, index: dict, version_id: str | None) -> dict:
    chunks = scope_chunks(db, index, scope_versions(db, version_id), "id,content_sha256")
    rows = stored(db, index, [c["id"] for c in chunks])
    present = [c for c in chunks if c["id"] in rows]
    return {"index": index["name"], "expected": len(chunks), "present": len(present),
            "missing": len(chunks) - len(present),
            "hash_mismatch": sum(rows[c["id"]].lower() != c["content_sha256"].lower() for c in present)}


def report(result: dict) -> None:
    print(json.dumps(result))
    if result["missing"] or result["hash_mismatch"]:
        raise Exit(6)


def literal(vector: list[float]) -> str:
    return "[" + ",".join(f"{x:.8g}" for x in vector) + "]"


def cmd_check(args, db: Db) -> None:
    report(reconcile(db, read_index(db, args.index), args.version))


def check_prompts(version: str) -> None:
    """Before any build: the cached prompt config must equal the pinned fixture, or the query strings differ."""
    try:
        config = cached_config(version)
    except (ImportError, OSError, ValueError):
        raise Exit(7, f"embedder unavailable: no cached config for {version}; run fetch") from None
    if config.get("prompts") != PINNED_PROMPTS[version] or config.get("default_prompt_name") is not None:
        raise Exit(10, f"prompt mismatch: cached prompt config for {version} differs from the pinned fixture, nothing embedded")


def cmd_build(args, db: Db) -> None:
    index = read_index(db, args.index)
    status = index["status"]
    if status in ("retired", "failed"):
        raise Exit(5, f"wrong state: index {index['name']} is {status}")
    versions = scope_versions(db, args.version)
    chunks = scope_chunks(db, index, versions, "id,text_for_embedding,content_sha256")
    have = stored(db, index, [c["id"] for c in chunks])
    todo = [c for c in chunks if c["id"] not in have]
    if todo and index["embedding_version"] in PINNED_PROMPTS:
        check_prompts(index["embedding_version"])
    embedder = get(index["embedding_version"]) if todo else None
    # Checked before any insert or status change: a chunk the model would cut gets a vector of the wrong text (P6).
    if todo and (long := embedder.over_limit([c["text_for_embedding"] for c in todo])):
        worst = ", ".join(f"{todo[i]['id']} ({n} of {limit} tokens)" for i, n, limit in long[:5])
        raise Exit(1, f"invalid input: {len(long)} chunk(s) longer than {index['name']} reads, nothing embedded, "
                      f"status unchanged: {worst}. Re-chunk those versions smaller, or use a model that reads longer input.")
    if status == "draft":
        db.set_status(index["id"], "building")
        status = "building"
    todo.sort(key=lambda c: c["text_for_embedding"])  # a fixed batch order: a rebuild batches the same texts together, whatever the random chunk ids
    for i in range(0, len(todo), INSERT_BATCH):
        batch = todo[i:i + INSERT_BATCH]
        vectors = embedder.embed_documents([c["text_for_embedding"] for c in batch])
        db.insert(index["storage_table"], [{"chunk_id": c["id"], "embedding": literal(v), "content_sha256": c["content_sha256"]}
                                           for c, v in zip(batch, vectors, strict=True)])
    result = reconcile(db, index, args.version)
    # Only a full build (no --version) proves the whole index, so only it moves building -> evaluating.
    if not (result["missing"] or result["hash_mismatch"]) and status == "building" and args.version is None:
        db.set_status(index["id"], "evaluating")
        status = "evaluating"
    print(f"embedded {len(todo)} chunks into {index['name']}; status {status}")
    report(result)


def cmd_fetch(args, db: Db) -> None:
    index = read_index(db, args.index)
    if index["embedding_version"] == MOCK_VERSION:
        print("nothing to fetch")
        return
    model, revision = index["embedding_version"].split("@", 1)
    weights = WEIGHTS.get(model)
    if not weights:
        raise Exit(7, f"download failed: no approved weights for {model}")
    try:
        from huggingface_hub import snapshot_download
        folder = Path(snapshot_download(repo_id=model, revision=revision, allow_patterns=[*SMALL_FILES, weights]))
    except Exception as error:  # noqa: BLE001 - any download failure is exit 7; the type is printed, never a path
        raise Exit(7, f"download failed: {type(error).__name__}") from None
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    total = 0
    for p in files:
        size = p.stat().st_size
        total += size
        print(f"{p.relative_to(folder)}\t{size}")
    weight = (folder / weights).stat().st_size if (folder / weights).is_file() else 0
    if not weight or total > weight + EXTRA_LIMIT:
        raise Exit(7, f"download failed: {total} bytes against {weight} bytes of approved weights")
    get(index["embedding_version"])  # proves offline loading; EmbedderError is exit 7
    print(f"fetched {model}@{revision[:8]}: {total} bytes")


def build_parser() -> Parser:
    parser = Parser(prog="python -m rag_api.worker.embed", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    for name, fn, versioned in (("fetch", cmd_fetch, False), ("build", cmd_build, True), ("check", cmd_check, True)):
        p = sub.add_parser(name)
        p.add_argument("--index", type=uuid_arg, required=True, help="embedding index id, from `indexes list`")
        if versioned:
            p.add_argument("--version", type=uuid_arg, help="one document version id (not a model version); default: all")
        else:
            p.set_defaults(version=None)
        p.set_defaults(func=fn)
    return parser


def run(args) -> None:
    actor, factory, _token = session()
    with factory() as client:
        args.func(args, Db(client, actor))


def main(argv: list[str] | None = None) -> int:
    return cli(build_parser(), argv)


def cli(parser: Parser, argv: list[str] | None) -> int:
    """Parses, runs args.func and maps every failure to the R5.4 item 2 exit codes. indexes.py shares it."""
    try:
        run(parser.parse_args(argv))
    except Exit as stop:
        if stop.message:
            print(stop.message, file=sys.stderr)
        return stop.code
    except EmbedderError:
        print("embedder unavailable: EMBEDDER_UNAVAILABLE (install the embed group and run `embed fetch`)", file=sys.stderr)
        return 7
    except PgError as error:
        code = error.code or ""
        print(f"database error: {code or 'no code'}" + (f": {error.message}" if error.message else ""), file=sys.stderr)
        return 2 if code == "42501" else 5 if code in ("22023", "55000", "P0002") else 3
    except Exception as error:  # noqa: BLE001 - R5.4 item 2
        print(f"internal error: {type(error).__name__}", file=sys.stderr)
        return 9
    return 0


if __name__ == "__main__":
    sys.exit(main())

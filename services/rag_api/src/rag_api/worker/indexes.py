"""Embedding index command line (card B9-S4-C, plan R5.2 and R5.4 items 1, 2, 19). Run from services/rag_api/:

    PYTHONPATH=src uv run python -m rag_api.worker.indexes list
    ... indexes status --index <uuid> --to <status> [--yes]
    ... indexes assign --index <uuid> --family <family> [--organisation <uuid>]
    ... indexes close --family <family> [--organisation <uuid>]

With --organisation the scope is organisation_private, otherwise global_authority. A rollback is `assign` with the
previous index. Sign-in as for the forms command line (README, section Forms). Exit codes as for `embed`.
"""

import argparse
import sys

from rag_api.embedders import MOCK_VERSION
from rag_api.postgrest import send
from rag_api.worker.embed import ROLE, Db, cli, read_index
from rag_api.worker.forms import Exit, Parser, uuid_arg

FAMILIES = ("body_rule_source", "accreditation_letter")
STATUSES = ("building", "evaluating", "approved", "active", "failed", "retired")
NO_WAY_BACK = ("failed", "retired")


def scope(args) -> tuple[str, str | None]:
    return ("organisation_private", args.organisation) if args.organisation else ("global_authority", None)


def rpc(db: Db, name: str, **body) -> None:
    send(db.client, "POST", f"/rest/v1/rpc/{name}", json={**body, "p_actor": db.actor, "p_actor_role": ROLE})


def open_assignments(db: Db, **filters) -> list[dict]:
    return db.get("retrieval_index_assignments", effective_to="is.null", order="effective_from",
                  select="scope_type,document_family,organisation_id,active_embedding_index_id,effective_from", **filters)


def names(db: Db) -> dict[str, str]:
    return {i["id"]: i["name"] for i in db.get("embedding_indexes", select="id,name")}


def cmd_list(_args, db: Db) -> None:
    for i in db.get("embedding_indexes", select="id,name,status,model", order="name"):
        print(f"{i['id']} {i['name']} {i['status']} {i['model']}")
    by_id = names(db)
    rows = open_assignments(db)
    print(f"{len(rows)} open assignment{'s' * (len(rows) != 1)}")
    for a in rows:
        print(f"{a['scope_type']} {a['document_family']} {a['organisation_id'] or '-'} "
              f"{by_id.get(a['active_embedding_index_id'], a['active_embedding_index_id'])} {a['effective_from']}")


def cmd_status(args, db: Db) -> None:
    index = read_index(db, args.index)
    if args.to in NO_WAY_BACK and not args.yes:
        raise Exit(1, "this status cannot be undone; add --yes")
    db.set_status(index["id"], args.to)
    print(f"{index['name']}: {index['status']} -> {args.to}")


def cmd_assign(args, db: Db) -> None:
    index = read_index(db, args.index)
    scope_type, org = scope(args)
    if scope_type == "global_authority" and index["embedding_version"] == MOCK_VERSION:
        raise Exit(1, "the mock index is for tests only and never serves global_authority; pass --organisation")
    current = open_assignments(db, scope_type=f"eq.{scope_type}", document_family=f"eq.{args.family}",
                               organisation_id=f"eq.{org}" if org else "is.null")
    previous = names(db).get(current[0]["active_embedding_index_id"]) if current else None
    rpc(db, "rag_assign_retrieval_index", p_scope_type=scope_type, p_organisation_id=org,
        p_document_family=args.family, p_embedding_index_id=index["id"])
    print(f"assigned {index['name']} to {scope_type} {args.family}; previous {previous or 'none'}")


def cmd_close(args, db: Db) -> None:
    scope_type, org = scope(args)
    rpc(db, "rag_close_retrieval_index_assignment", p_scope_type=scope_type, p_organisation_id=org,
        p_document_family=args.family)
    print(f"closed {scope_type} {args.family}; now lexical only")


def build_parser() -> Parser:
    parser = Parser(prog="python -m rag_api.worker.indexes", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("list").set_defaults(func=cmd_list)
    p = sub.add_parser("status")
    p.add_argument("--index", type=uuid_arg, required=True, help="embedding index id, from `indexes list`")
    p.add_argument("--to", choices=STATUSES, required=True)
    p.add_argument("--yes", action="store_true", help="confirm failed or retired, which cannot be undone")
    p.set_defaults(func=cmd_status)
    for name, fn in (("assign", cmd_assign), ("close", cmd_close)):
        p = sub.add_parser(name)
        if name == "assign":
            p.add_argument("--index", type=uuid_arg, required=True, help="embedding index id, from `indexes list`")
        p.add_argument("--family", choices=FAMILIES, required=True)
        p.add_argument("--organisation", type=uuid_arg, help="organisation id; omit for global_authority (every organisation)")
        p.set_defaults(func=fn)
    return parser


def main(argv: list[str] | None = None) -> int:
    return cli(build_parser(), argv)


if __name__ == "__main__":
    sys.exit(main())

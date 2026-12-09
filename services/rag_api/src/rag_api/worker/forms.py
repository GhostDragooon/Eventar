"""Staff command line for form field maps (card B9-F2-A). Run from services/rag_api/:

    PYTHONPATH=src uv run python -m rag_api.worker.forms <command> [options]

Commands: extract, register, approve-document, withdraw-document, show, suggest, cite, review, unlink, retire, approve. `extract` needs no environment.
Every other command reads the staff token from RAG_STAFF_JWT, or from the session `login` saved (rag_api.worker.login), and the database settings from the environment
(see README.md, section "Forms").

Exit 0 ok; 1 invalid input; 2 not authorised; 3 database, function or API error; 4 auth service unavailable.
Never prints a token or an email.
"""

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from rag_api.forms.extract import ExtractError, build_overlay_map, extract_acroform
from rag_api.forms.models import FieldMap

ROLE = "eventar_staff"
HINTS = {
    "encrypted_pdf": "encrypted_pdf: the PDF is password protected. Ask the publisher for an unprotected copy.",
    "unreadable_pdf": "unreadable_pdf: pypdf cannot read this file. Check that it opens in a PDF viewer, or ask the publisher for another copy.",
    "no_acroform_use_overlay": "no_acroform_use_overlay: the PDF has no fillable fields. Use --fill-method overlay with --spec (README, section Forms).",
}
REP = {"Prefer": "return=representation"}
FILE_EMBED = "documents(source_filename)"


class Exit(Exception):
    def __init__(self, code: int, message: str = ""):
        super().__init__(message)
        self.code, self.message = code, message


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit 2
        raise Exit(1, f"{message}. Run with --help for usage.")


def uuid_arg(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a UUID") from None


def date_arg(value: str) -> str:
    try:
        ok = datetime.date.fromisoformat(value).isoformat() == value  # fromisoformat also takes 20260301 and week dates
    except ValueError:
        ok = False
    if not ok:
        raise argparse.ArgumentTypeError(f"{value!r} is not a date written YYYY-MM-DD")
    return value


def describe(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())


# ---------------------------------------------------------------- database

class Db:
    """PostgREST over the privileged client. Every failure becomes Exit(3) with the response `message` only."""

    def __init__(self, client: httpx.Client, actor: str, token: str = ""):
        self.client, self.actor, self.token = client, actor, token

    def _send(self, method: str, path: str, **kwargs):
        try:
            res = self.client.request(method, path, **kwargs)
        except httpx.HTTPError:
            raise Exit(3, "database unreachable") from None
        if res.status_code >= 400:
            try:
                message = res.json().get("message")
            except (ValueError, AttributeError):
                message = None
            raise Exit(3, message if isinstance(message, str) and message else f"database error {res.status_code}")
        try:
            return res.json() if res.content else None
        except ValueError:
            raise Exit(3, "unexpected response from the database") from None

    def get(self, table: str, **params) -> list:
        rows = self._send("GET", f"/rest/v1/{table}", params=params)
        if not isinstance(rows, list):
            raise Exit(3, "unexpected response from the database")
        return rows

    def patch(self, table: str, row: dict, **params) -> list:
        rows = self._send("PATCH", f"/rest/v1/{table}", params=params, json=row, headers=REP)
        if not isinstance(rows, list):
            raise Exit(3, "unexpected response from the database")
        return rows

    def insert(self, table: str, row: dict) -> dict:
        rows = self._send("POST", f"/rest/v1/{table}", json=row, headers=REP)
        if not isinstance(rows, list) or len(rows) != 1:
            raise Exit(3, "unexpected response from the database")
        return rows[0]

    def rpc(self, name: str, args: dict):
        return self._send("POST", f"/rest/v1/rpc/{name}", json={**args, "p_actor": self.actor, "p_actor_role": ROLE})


def embedded(row: dict, key: str) -> dict:
    """PostgREST returns a to-one embed as an object, or as a one-item list when it cannot tell."""
    value = row.get(key)
    if isinstance(value, list):
        value = value[0] if len(value) == 1 else None
    return value if isinstance(value, dict) else {}


def approved_template_ids(db: Db, document_id: str) -> list[str]:
    rows = db.get("form_templates", map_status="eq.approved", select="id,document_versions!inner(document_id)",
                  **{"document_versions.document_id": f"eq.{document_id}"})
    return sorted(r["id"] for r in rows)


def document_links(db: Db, document_id: str) -> list[dict]:
    """Every revision link that touches this document, with the form on the other side and its approved templates."""
    ids = [v["id"] for v in db.get("document_versions", document_id=f"eq.{document_id}", select="id")]
    if not ids:
        return []
    inside = f"in.({','.join(ids)})"
    side = f"document_versions!{{}}(document_id,declared_version,{FILE_EMBED})"
    found = db.get("document_relationships", relationship_type="eq.supersedes",
                   select=f"id,new:{side.format('source_document_version_id')},old:{side.format('target_document_version_id')}",
                   **{"or": f"(source_document_version_id.{inside},target_document_version_id.{inside})"})
    links = []
    for row in sorted(found, key=lambda r: r["id"]):
        new, old = embedded(row, "new"), embedded(row, "old")
        here = new.get("document_id") == document_id
        other = old if here else new
        other_id = other.get("document_id")
        links.append({"relation": "replaces" if here else "replaced_by",
                      "file": embedded(other, "documents").get("source_filename"), "version": other.get("declared_version"),
                      "document_id": other_id, "approved_template_ids": approved_template_ids(db, other_id) if other_id else []})
    return links


def session():
    """Order (a) and (b): import the environment-bound modules, then authorise. Returns (actor id, client factory)."""
    try:
        from rag_api.auth import membership, staff_session, tokens
        from rag_api.privileged import client
    except RuntimeError as error:  # settings names the missing variable
        raise Exit(1, str(error)) from None
    try:
        token = staff_session.token()
    except staff_session.SessionError as error:
        raise Exit(error.code, str(error)) from None
    if not token:
        raise Exit(2, "not signed in: run `PYTHONPATH=src uv run python -m rag_api.worker.login login --email <you>` (README, Forms). Scripts may set RAG_STAFF_JWT instead.")
    try:
        claims = tokens.verify_token(token)
        staff = membership.resolve_staff(token, claims)
    except membership.NotAuthorised:
        raise Exit(2, "not authorised: the token is invalid or expired, or its address is not an active staff member. "
                      "Sign in again; if that does not help, ask an admin.") from None
    except membership.AuthUnavailable:
        raise Exit(4, "auth service unavailable") from None
    if staff.role != ROLE:
        raise Exit(2, f"not authorised: this command needs the {ROLE} role")
    return claims["sub"], client.privileged_client, token


def with_db(fn):
    def run(args):
        actor, factory, token = session()
        with factory() as client:
            fn(args, Db(client, actor, token))

    return run


# ---------------------------------------------------------------- commands

def cmd_extract(args) -> None:
    if args.fill_method == "overlay" and not args.spec:
        raise Exit(1, "--spec is required for --fill-method overlay")
    if args.fill_method == "acroform" and args.spec:
        raise Exit(1, "--spec is only for --fill-method overlay")
    for target in (args.pdf, args.spec):
        if target and args.out.exists() and args.out.samefile(target):
            raise Exit(1, f"--out must not be {'--pdf' if target is args.pdf else '--spec'}: it would overwrite the input")
    try:
        pdf = args.pdf.read_bytes()
        spec = args.spec.read_text(encoding="utf-8") if args.spec else ""
    except (OSError, UnicodeDecodeError) as error:
        raise Exit(1, f"cannot read input: {error}") from None
    try:
        if args.fill_method == "acroform":
            fm, warnings = extract_acroform(pdf, args.pdf.name)
        else:
            fm, warnings = build_overlay_map(pdf, args.pdf.name, spec)
    except ExtractError as error:
        raise Exit(1, HINTS[error.code]) from None
    except ValidationError as error:
        raise Exit(1, f"invalid --spec: {describe(error)}") from None
    try:
        args.out.write_text(fm.model_dump_json(indent=2) + "\n", encoding="utf-8")
    except OSError as error:
        raise Exit(1, f"cannot write --out: {error}") from None
    for warning in warnings:
        print(json.dumps(warning), file=sys.stderr)


@with_db
def cmd_register(args, db: Db) -> None:
    try:
        fm = FieldMap.model_validate_json(args.map.read_bytes())
        pdf = args.pdf.read_bytes()
    except (OSError, ValueError) as error:
        raise Exit(1, f"--map or --pdf: {describe(error) if isinstance(error, ValidationError) else error}") from None
    if hashlib.sha256(pdf).hexdigest() != fm.template_sha256:
        raise Exit(1, "the SHA-256 of --pdf does not equal template_sha256 in --map")
    if not args.body.strip() or not args.declared_version.strip():
        raise Exit(1, "--body and --declared-version must not be blank")
    sha = fm.template_sha256

    bodies = db.get("accrediting_bodies", short_name=f"eq.{args.body}", select="id")
    if len(bodies) != 1:
        raise Exit(1, f"body {args.body!r}: expected exactly one accrediting body, found {len(bodies)}")
    body_id = bodies[0]["id"]

    path = f"rag/templates/{sha}.pdf"
    docs = db.get("documents", storage_path=f"eq.{path}", select="id,body_id,family")
    if docs:
        if docs[0]["body_id"] != body_id or docs[0]["family"] != "template_form":
            raise Exit(1, "template already registered for another body")
        doc_id = docs[0]["id"]
    else:
        doc_id = db.insert("documents", {
            "scope_type": "global_authority", "body_id": body_id, "family": "template_form",
            "source_filename": args.pdf.name, "source_mime": "application/pdf",
            "source_sha256": "\\x" + sha, "storage_path": path})["id"]

    versions = db.get("document_versions", document_id=f"eq.{doc_id}", declared_version=f"eq.{args.declared_version}",
                      select="id,effective_from")
    if len(versions) > 1:
        raise Exit(1, "more than one document version has this declared version")
    stored = versions[0].get("effective_from") if versions else None
    if versions and args.effective_from and stored and stored != args.effective_from:
        raise Exit(1, f"version {args.declared_version!r} is already registered with effective_from {stored}, "
                      f"not {args.effective_from}. A set date is never changed: stop and tell Ivan.")
    if versions and args.effective_from and not stored:
        # Only a missing date is filled in; the filter makes it atomic. ponytail: unaudited, like the column grant; an audited definer if dates ever drive more than approval order.
        if not db.patch("document_versions", {"effective_from": args.effective_from}, id=f"eq.{versions[0]['id']}", effective_from="is.null"):
            raise Exit(3, "the date was set by someone else just now; run the same command again")
    version_id = versions[0]["id"] if versions else db.insert("document_versions", {
        "document_id": doc_id, "declared_version": args.declared_version, "parser_policy_version": "forms-v1",
        **({"effective_from": args.effective_from} if args.effective_from else {})})["id"]

    if args.supersedes:
        db.rpc("rag_link_form_revision", {"p_document_version_id": version_id, "p_superseded_template_id": args.supersedes})
        old = db.get("form_templates", id=f"eq.{args.supersedes}", select="document_versions(document_id)")
        old_doc = embedded(old[0], "document_versions").get("document_id") if old else None
        if not old_doc:
            raise Exit(3, "cannot read the superseded form after linking; run the same command again")
        print(json.dumps({"code": "superseded_form", "document_id": old_doc,
                          "approved_template_ids": approved_template_ids(db, old_doc)}), file=sys.stderr)

    template_id = db.rpc("rag_create_form_template", {
        "p_document_version_id": version_id, "p_fill_method": fm.fill_method, "p_page_count": fm.page_count,
        "p_extraction_tool_version": fm.extraction_tool_version, "p_value_registry_version": fm.value_registry_version,
        "p_fields": json.loads(fm.model_dump_json())["fields"]})
    if not isinstance(template_id, str):
        raise Exit(3, "unexpected response from the database")
    print(template_id)


@with_db
def cmd_approve_document(args, db: Db) -> None:
    rows = db.get("form_templates", id=f"eq.{args.template_id}", select="document_version_id")
    if not rows:
        raise Exit(1, "template not found")
    db.rpc("rag_record_document_approval", {
        "p_document_version_id": rows[0]["document_version_id"], "p_approval_status": "approved", "p_approval_basis": args.basis})


@with_db
def cmd_withdraw_document(args, db: Db) -> None:
    if not args.reason.strip():
        raise Exit(1, "--reason must not be blank")
    rows = db.get("form_templates", id=f"eq.{args.template_id}",
                  select=f"document_version_id,map_status,document_versions(declared_version,{FILE_EMBED})")
    if not rows:
        raise Exit(1, "template not found")
    db.rpc("rag_record_document_approval", {
        "p_document_version_id": rows[0]["document_version_id"], "p_approval_status": "withdrawn", "p_approval_basis": args.reason})
    version = embedded(rows[0], "document_versions")
    print(json.dumps({"code": "withdrawn", "template_id": args.template_id, "file": embedded(version, "documents").get("source_filename"),
                      "version": version.get("declared_version"), "map_status": rows[0]["map_status"]}), file=sys.stderr)
    if rows[0]["map_status"] == "approved":
        print("The map is still approved and still in use. Run retire for it, then show to check. "
              "approve-document undoes this withdrawal if it was a mistake.", file=sys.stderr)


@with_db
def cmd_cite(args, db: Db) -> None:
    if not args.quote.strip():
        raise Exit(1, "--quote must not be blank")
    if len(args.quote) > 240:
        raise Exit(1, f"--quote is {len(args.quote)} characters; the limit is 240. Quote the shortest sentence that states the rule.")
    trace = {"p_retrieval_query_id": args.retrieval_query_id} if args.retrieval_query_id else {}
    try:
        citation_id = db.rpc("rag_add_form_field_citation", {
            "p_field_id": args.field_id, "p_chunk_id": args.chunk_id, "p_quote": args.quote, "p_proposed_by_kind": "staff", **trace})
    except Exit as stop:
        if trace and "retrieval_query_id" in stop.message:
            raise Exit(3, "--retrieval-query-id is not a recorded search: copy the first line suggest printed, or leave the flag out") from None
        raise
    if not isinstance(citation_id, str):
        raise Exit(3, "unexpected response from the database")
    print(citation_id)


@with_db
def cmd_show(args, db: Db) -> None:
    rows = db.get("form_templates", id=f"eq.{args.template_id}", select=(
        "id,map_status,document_versions(id,document_id,review_status,declared_version,effective_from,effective_to,documents(source_filename)),"
        "form_fields(id,ordinal,field_key,label_text,field_type,value_source,needs_citation,review_status,"
        "form_field_citations(id,chunk_id,quote,review_status))"))
    if not rows:
        raise Exit(1, "template not found")
    row = rows[0]
    version = embedded(row, "document_versions")
    document_id = version.get("document_id")
    status = version.get("review_status")
    if version.get("id"):  # a withdrawal is stored as "pending", the same as never approved: say which it is
        latest = db.get("document_approvals", document_version_id=f"eq.{version['id']}", select="approval_status",
                        order="created_at.desc,id.desc", limit="1")
        if latest and latest[0].get("approval_status") == "withdrawn":
            status = "withdrawn"
    approved = approved_template_ids(db, document_id) if document_id else []
    links = document_links(db, document_id) if document_id else []
    fields = []
    for f in sorted(row.get("form_fields") or [], key=lambda f: f["ordinal"]):
        fields.append({
            **{k: f[k] for k in ("id", "ordinal", "field_key", "label_text", "field_type", "value_source", "needs_citation", "review_status")},
            "citations": [{k: c[k] for k in ("id", "chunk_id", "quote", "review_status")}
                          for c in sorted(f.get("form_field_citations") or [], key=lambda c: c["id"])]})
    print(json.dumps({
        "template_id": row["id"], "map_status": row["map_status"], "document_review_status": status,
        "source_filename": embedded(version, "documents").get("source_filename"),
        "declared_version": version.get("declared_version"),
        "effective_from": version.get("effective_from"), "effective_to": version.get("effective_to"),
        "approved_template_ids": approved, "links": links, "fields": fields}, indent=2))


STOP = {"a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for", "from", "how", "in", "is", "it", "many", "much",
        "of", "on", "or", "per", "the", "to", "what", "when", "which", "with"}
SUGGEST_NOTE = ("These are search results, not answers. Read the passage. "
                "The database refuses a passage from another body or an unapproved version.")
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def check_query(text: str, what: str) -> str:
    text = text.strip()
    if not text:
        raise Exit(1, "the search words are blank: pass --query" if what == "the field label" else "--query is blank")
    if len(text) > 500 or "\x00" in text:
        raise Exit(1, f"{what} must be 1 to 500 characters with no NUL; pass other words with --query")
    return text


def api_base() -> str:
    base = os.environ.get("RAG_API_URL", "http://127.0.0.1:8100").rstrip("/")
    try:
        parts = urlsplit(base)
        ok = parts.scheme in ("http", "https") and parts.hostname
    except ValueError:
        ok = False
    if not ok:
        raise Exit(1, "RAG_API_URL is not an http or https address")
    if parts.scheme == "http" and parts.hostname not in LOCAL_HOSTS:
        raise Exit(1, "RAG_API_URL: the staff token must not go over plain http to another host; use https")
    return base


def clean(value) -> str:
    """Printable text for the terminal: a PDF can hold control characters, and an escape code must not reach the screen."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "\ufffd", str(value))


def sh_quote(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


@with_db
def cmd_suggest(args, db: Db) -> None:
    if args.query is not None:
        query = check_query(args.query, "--query")
    rows = db.get("form_fields", id=f"eq.{args.field_id}", select="label_text")
    if not rows:
        raise Exit(1, "field not found")
    if args.query is None:
        query = check_query(rows[0]["label_text"] or "", "the field label")
    words = set(re.findall(r"\w+", query.lower())) - STOP
    base = api_base()
    shown = re.sub(r"//[^/@]*@", "//", base)  # no user:password in a message
    try:
        res = httpx.post(f"{base}/retrieve", timeout=30, headers={"Authorization": f"Bearer {db.token}"},
                         json={"query": query, "use_case": "rule_lookup", "document_families": ["body_rule_source"]})
    except httpx.HTTPError:
        raise Exit(3, f"cannot reach the API at {shown}: start it on that port, or check RAG_API_URL") from None
    if res.status_code != 200:
        try:
            code = res.json().get("error")
        except (ValueError, AttributeError):
            code = None
        code = code if isinstance(code, str) else ""
        line = f"HTTP {res.status_code} {code}".strip()
        if res.status_code == 401:
            raise Exit(2, f"not authorised ({line}): the token is invalid or expired. Sign in again.")
        if res.status_code == 403:
            raise Exit(2, f"not authorised ({line}): this account may not search. Ask an admin.")
        if code == "AUTH_UNAVAILABLE":
            raise Exit(4, f"auth service unavailable ({line}): check the Supabase stack and try again")
        raise Exit(3, f"retrieve failed: {line}")
    try:
        data = res.json()
        lines = [str(uuid.UUID(data["query_id"]))]
        if data["status"] == "pass" and data["results"]:
            for n, r in enumerate(data["results"][:5], 1):
                where = r["source_location"]
                text_lines = [ln.strip() for ln in r["text"].splitlines() if ln.strip()]
                # the line with the most search words (whole words), not the chunk's first line: a chunk holds many lines
                hits = [len(words & set(re.findall(r"\w+", ln.lower()))) for ln in text_lines]
                best = max(range(len(text_lines)), key=lambda i: hits[i], default=None)
                matched = best is not None and hits[best] > 0
                first = text_lines[best if matched else 0][:240] if text_lines else ""
                lines += [f"{n}. {uuid.UUID(r['chunk_id'])}",
                          f"   {clean(r['source_title'])} | version {clean(r['declared_version'])} | page {clean(where['page_start'] or '?')} | "
                          f"{clean(' > '.join(where['section_path'] or []))}",
                          f"   {'quote' if matched else 'first line (no line holds your words)'}: {sh_quote(clean(first))}"]
            note = True
        else:
            lines.append("no passage: " + (", ".join(data["gate_reason_codes"]) or "no results"))
            note = False
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Exit(3, "unexpected answer from the API") from None
    print("\n".join(lines))
    if note:
        print(SUGGEST_NOTE, file=sys.stderr)


@with_db
def cmd_review(args, db: Db) -> None:
    db.rpc("rag_review_form_item", {"p_item_kind": args.item, "p_item_id": args.id, "p_decision": args.decision})


@with_db
def cmd_unlink(args, db: Db) -> None:
    links: dict = {}
    rows = db.get("form_templates", id=f"eq.{args.template_id}", select="document_versions(document_id)")
    if rows:
        doc_id = embedded(rows[0], "document_versions").get("document_id")
        ids = [v["id"] for v in db.get("document_versions", document_id=f"eq.{doc_id}", select="id")] if doc_id else []
        if ids:
            side = f"document_versions!{{}}(declared_version,{FILE_EMBED})"
            found = db.get(
                "document_relationships", relationship_type="eq.supersedes",
                target_document_version_id=f"in.({','.join(ids)})",
                select=f"id,new:{side.format('source_document_version_id')},old:{side.format('target_document_version_id')}")
            links = {r["id"]: r for r in found}
    removed = db.rpc("rag_unlink_form_revision", {"p_superseded_template_id": args.template_id, "p_reason": args.reason})
    if not isinstance(removed, list):
        raise Exit(3, "unexpected response from the database")
    for relationship_id in removed:
        row = links.get(relationship_id, {})
        new, old = embedded(row, "new"), embedded(row, "old")
        print(json.dumps({
            "code": "unlinked", "new_file": embedded(new, "documents").get("source_filename"), "new_version": new.get("declared_version"),
            "old_file": embedded(old, "documents").get("source_filename"), "old_version": old.get("declared_version")}), file=sys.stderr)


@with_db
def cmd_retire(args, db: Db) -> None:
    rows = db.get("form_templates", id=f"eq.{args.template_id}", select=f"document_versions(declared_version,{FILE_EMBED})")
    version = embedded(rows[0], "document_versions") if rows else {}
    db.rpc("rag_retire_form_map", {"p_template_id": args.template_id, "p_reason": args.reason})
    print(json.dumps({"code": "retired", "template_id": args.template_id,
                      "file": embedded(version, "documents").get("source_filename"), "version": version.get("declared_version")}),
          file=sys.stderr)


@with_db
def cmd_approve(args, db: Db) -> None:
    print(db.rpc("rag_approve_form_map", {"p_template_id": args.template_id}))


# ---------------------------------------------------------------- arguments

def build_parser() -> Parser:
    parser = Parser(prog="rag_api.worker.forms", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser, metavar="command")

    def add(name, fn, help_text):
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(func=fn)
        return p

    p = add("extract", cmd_extract, "draft a field map from a template PDF (no network)")
    p.add_argument("--pdf", type=Path, required=True)
    p.add_argument("--fill-method", choices=["acroform", "overlay"], required=True)
    p.add_argument("--spec", type=Path, help="overlay only: a JSON list of fields")
    p.add_argument("--out", type=Path, required=True, help="the draft map; overwritten")

    p = add("register", cmd_register, "register a PDF and its map; prints the template id")
    p.add_argument("--map", type=Path, required=True)
    p.add_argument("--pdf", type=Path, required=True)
    p.add_argument("--body", required=True, help="accrediting body short name")
    p.add_argument("--declared-version", required=True)
    p.add_argument("--supersedes", type=uuid_arg, help="template id of the older form this PDF replaces")
    p.add_argument("--effective-from", type=date_arg, help="YYYY-MM-DD; needed when two versions of one PDF file are approved, so they can be ordered")

    p = add("approve-document", cmd_approve_document, "approve the template's PDF")
    p.add_argument("--template-id", type=uuid_arg, required=True)
    p.add_argument("--basis", required=True)

    p = add("withdraw-document", cmd_withdraw_document, "withdraw this version of the template's PDF (run retire for its map first; see README, A withdrawn revision)")
    p.add_argument("--template-id", type=uuid_arg, required=True)
    p.add_argument("--reason", required=True)

    p = add("show", cmd_show, "print a map with its review state, its document's approved maps, links and effective dates")
    p.add_argument("--template-id", type=uuid_arg, required=True)

    p = add("cite", cmd_cite, "add a staff citation to a field (then review it); prints the citation id")
    p.add_argument("--field-id", type=uuid_arg, required=True)
    p.add_argument("--chunk-id", type=uuid_arg, required=True)
    p.add_argument("--quote", required=True, help="exact text from the chunk, 1 to 240 characters")
    p.add_argument("--retrieval-query-id", type=uuid_arg, help="the first line that suggest printed; records which search found the passage")

    p = add("suggest", cmd_suggest, "search the rule documents for passages that state a field's requirement; prints a search id and up to 5 candidates")
    p.add_argument("--field-id", type=uuid_arg, required=True)
    p.add_argument("--query", help="search words; default is the field's label")

    p = add("review", cmd_review, "approve or reject one field or citation")
    p.add_argument("--item", choices=["field", "citation"], required=True)
    p.add_argument("--id", type=uuid_arg, required=True)
    p.add_argument("--decision", choices=["approved", "rejected"], required=True)

    p = add("unlink", cmd_unlink, "remove the revision link of an older form")
    p.add_argument("--template-id", type=uuid_arg, required=True, help="the id that was passed to --supersedes")
    p.add_argument("--reason", required=True)

    p = add("retire", cmd_retire, "retire an approved map (cannot be undone)")
    p.add_argument("--template-id", type=uuid_arg, required=True)
    p.add_argument("--reason", required=True)

    p = add("approve", cmd_approve, "approve a reviewed map; prints its hash")
    p.add_argument("--template-id", type=uuid_arg, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        args.func(args)
    except Exit as stop:
        if stop.message:
            print(stop.message, file=sys.stderr)
        return stop.code
    return 0


if __name__ == "__main__":
    sys.exit(main())

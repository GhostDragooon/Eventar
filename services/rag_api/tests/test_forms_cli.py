import hashlib
import io
import json
import subprocess
import sys
import types
from pathlib import Path

import httpx
import pytest
from reportlab.pdfgen import canvas

from rag_api.auth.membership import AuthUnavailable, NotAuthorised, Staff
from rag_api.forms.extract import extract_acroform
from rag_api.worker.forms import main

SRC = str(Path(__file__).resolve().parents[1] / "src")
ACTOR = "11111111-1111-4111-8111-111111111111"
ORG = "12121212-1212-4212-8212-121212121212"
TOKEN = "header.payload.secret-signature"
T_OLD, T_NEW, D_OLD, D_NEW = (f"{n}{n}{n}{n}{n}{n}{n}{n}-{n}{n}{n}{n}-4{n}{n}{n}-8{n}{n}{n}-{n * 12}" for n in "2345")
BODY, DOC, VER, R1, R2, V1, V2 = (f"{n}{n}{n}{n}{n}{n}{n}{n}-{n}{n}{n}{n}-4{n}{n}{n}-8{n}{n}{n}-{n * 12}" for n in "6789abc")
OTHER_BODY = "dddddddd-dddd-4ddd-8ddd-dddddddddddd"


def pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(300, 400))
    c.acroForm.textfield(name="Full Name", x=10, y=300, width=100, height=20, fieldFlags="")
    c.showPage()
    c.save()
    return buf.getvalue()


class Db:
    """A recording stand-in for PostgREST. routes: {(METHOD, "/rest/v1/x"): (status, json) | callable(params, body)}."""

    def __init__(self, **routes):
        self.routes, self.calls = {}, []
        for key, value in routes.items():
            method, _, path = key.partition(" ")
            self.routes[(method, "/rest/v1/" + path)] = value

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, params, body))
        route = self.routes.get((request.method, request.url.path))
        if route is None:
            return httpx.Response(500, json={"message": f"unexpected {request.method} {request.url.path}"})
        status, data = route(params, body) if callable(route) else route
        return httpx.Response(status, json=data)

    def names(self):
        return [f"{m} {p.removeprefix('/rest/v1/')}" for m, p, _, _ in self.calls]

    def call(self, name):
        return next(c for c in self.calls if f"{c[0]} {c[1].removeprefix('/rest/v1/')}" == name)


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("RAG_STAFF_JWT", TOKEN)
    state = {"role": "eventar_staff"}

    def install(db):
        monkeypatch.setattr("rag_api.auth.tokens.verify_token", lambda t: {"sub": ACTOR, "email": "s@example.test"})
        monkeypatch.setattr("rag_api.auth.membership.resolve_staff", lambda t, c: Staff(id=ACTOR, role=state["role"], organisation_id=ORG))
        monkeypatch.setattr(
            "rag_api.privileged.client.privileged_client",
            lambda: httpx.Client(base_url="http://127.0.0.1:54321", transport=httpx.MockTransport(db)),
        )

    install.state = state
    return install


def run(argv, capsys):
    code = main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def jlines(text):
    return [json.loads(line) for line in text.splitlines() if line.startswith("{")]


# ---------------------------------------------------------------- extract (no environment)

def test_extract_acroform_writes_the_map_and_warns(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("RAG_STAFF_JWT", raising=False)
    pdf, out = tmp_path / "t.pdf", tmp_path / "map.json"
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.acroForm.textfield(name="Name", x=10, y=100, width=50, height=10, fieldFlags="")
    c.acroForm.radio(name="g", value="a", x=10, y=50, size=12)
    c.acroForm.radio(name="g", value="b", x=40, y=50, size=12)
    c.showPage()
    c.save()
    pdf.write_bytes(buf.getvalue())
    out.write_text("old")
    code, stdout, err = run(["extract", "--pdf", str(pdf), "--fill-method", "acroform", "--out", str(out)], capsys)
    assert code == 0 and stdout == ""
    data = json.loads(out.read_text())
    assert data["template_filename"] == "t.pdf" and data["fill_method"] == "acroform"
    assert jlines(err) == [{"code": "unsupported_field", "name": "g"}]


def test_extract_overlay_needs_spec_and_acroform_forbids_it(tmp_path, capsys):
    pdf, spec, out = tmp_path / "t.pdf", tmp_path / "s.json", tmp_path / "m.json"
    pdf.write_bytes(pdf_bytes())
    spec.write_text(json.dumps([{
        "field_key": "n", "pdf_field_name": None, "page": 1, "rect": {"x": 1, "y": 1, "w": 5, "h": 5},
        "label_text": "N", "field_type": "text", "required": True, "condition": None, "value_source": "attendee_entered"}]))
    base = ["extract", "--pdf", str(pdf), "--out", str(out)]
    code, _, err = run([*base, "--fill-method", "overlay"], capsys)
    assert code == 1 and "--spec is required" in err
    code, _, err = run([*base, "--fill-method", "acroform", "--spec", str(spec)], capsys)
    assert code == 1 and "--spec is only for" in err
    assert not out.exists()
    code, _, _ = run([*base, "--fill-method", "overlay", "--spec", str(spec)], capsys)
    assert code == 0 and json.loads(out.read_text())["fill_method"] == "overlay"


@pytest.mark.parametrize(
    "content, needle",
    [(b"not a pdf", "unreadable_pdf"), (None, "no_acroform_use_overlay")],
)
def test_extract_errors_exit_1_with_the_code(tmp_path, capsys, content, needle):
    pdf = tmp_path / "t.pdf"
    if content is None:
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        c.showPage()
        c.save()
        content = buf.getvalue()
    pdf.write_bytes(content)
    code, _, err = run(["extract", "--pdf", str(pdf), "--fill-method", "acroform", "--out", str(tmp_path / "m.json")], capsys)
    assert code == 1 and needle in err and not (tmp_path / "m.json").exists()


def test_extract_bad_spec_and_missing_pdf_exit_1(tmp_path, capsys):
    pdf, spec = tmp_path / "t.pdf", tmp_path / "s.json"
    pdf.write_bytes(pdf_bytes())
    spec.write_text("[]")
    out = str(tmp_path / "m.json")
    assert run(["extract", "--pdf", str(pdf), "--fill-method", "overlay", "--spec", str(spec), "--out", out], capsys)[0] == 1
    assert run(["extract", "--pdf", str(tmp_path / "nope.pdf"), "--fill-method", "acroform", "--out", out], capsys)[0] == 1


def test_extract_runs_with_an_empty_environment_and_others_name_the_missing_variable(tmp_path):
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(pdf_bytes())
    base = [sys.executable, "-m", "rag_api.worker.forms"]
    env = {"PYTHONPATH": SRC}
    ok = subprocess.run([*base, "extract", "--pdf", str(pdf), "--fill-method", "acroform", "--out", str(tmp_path / "m.json")],
                        capture_output=True, text=True, env=env)
    assert ok.returncode == 0, ok.stderr
    show = subprocess.run([*base, "show", "--template-id", T_OLD], capture_output=True, text=True, env=env)
    assert show.returncode == 1 and "SUPABASE_URL" in show.stderr and "Traceback" not in show.stderr


# ---------------------------------------------------------------- argument and auth exits

def test_argument_errors_exit_1(capsys):
    for argv in ([], ["nope"], ["show"], ["register"], ["review", "--item", "x", "--id", T_OLD, "--decision", "approved"]):
        code, _, err = run(argv, capsys)
        assert code == 1 and "Run with --help for usage." in err


def test_missing_token_exits_2_and_no_database_call(env, capsys, monkeypatch):
    db = Db()
    env(db)
    monkeypatch.delenv("RAG_STAFF_JWT")
    assert run(["show", "--template-id", T_OLD], capsys)[0] == 2
    assert db.calls == []


@pytest.mark.parametrize("failure, code", [("denied", 2), ("unavailable", 4), ("role", 2)])
def test_auth_failures(env, capsys, monkeypatch, failure, code):
    db = Db()
    env(db)
    if failure == "denied":
        monkeypatch.setattr("rag_api.auth.tokens.verify_token", lambda t: (_ for _ in ()).throw(NotAuthorised("TOKEN_INVALID")))
    elif failure == "unavailable":
        monkeypatch.setattr("rag_api.auth.tokens.verify_token", lambda t: (_ for _ in ()).throw(AuthUnavailable("JWKS_UNAVAILABLE")))
    else:
        env.state["role"] = "body_admin"
    c, out, err = run(["approve", "--template-id", T_OLD], capsys)
    assert c == code and db.calls == []
    assert TOKEN not in out + err and "secret-signature" not in out + err


# ---------------------------------------------------------------- register

def register_fixture(tmp_path, **over):
    pdf = tmp_path / "form.pdf"
    pdf.write_bytes(pdf_bytes())
    fm, _ = extract_acroform(pdf.read_bytes(), "form.pdf")
    mp = tmp_path / "map.json"
    mp.write_text(fm.model_dump_json())
    argv = ["register", "--map", str(mp), "--pdf", str(pdf), "--body", "HKCP", "--declared-version", "2026-a"]
    return argv, fm, pdf


def register_db(**over):
    routes = {
        "GET accrediting_bodies": (200, [{"id": BODY}]),
        "GET documents": (200, []),
        "POST documents": (201, [{"id": DOC}]),
        "GET document_versions": (200, []),
        "POST document_versions": (201, [{"id": VER}]),
        "POST rpc/rag_create_form_template": (200, T_NEW),
    }
    routes.update(over)
    return Db(**routes)


def test_register_creates_document_version_and_template(env, tmp_path, capsys):
    argv, fm, pdf = register_fixture(tmp_path)
    db = register_db()
    env(db)
    code, out, err = run(argv, capsys)
    assert code == 0 and out == T_NEW + "\n" and err == ""
    assert db.names() == ["GET accrediting_bodies", "GET documents", "POST documents", "GET document_versions",
                          "POST document_versions", "POST rpc/rag_create_form_template"]
    assert db.call("GET accrediting_bodies")[2] == {"short_name": "eq.HKCP", "select": "id"}
    sha = fm.template_sha256
    assert db.call("GET documents")[2]["storage_path"] == f"eq.rag/templates/{sha}.pdf"
    assert db.call("POST documents")[3] == {
        "scope_type": "global_authority", "body_id": BODY, "family": "template_form", "source_filename": "form.pdf",
        "source_mime": "application/pdf", "source_sha256": "\\x" + sha, "storage_path": f"rag/templates/{sha}.pdf"}
    assert db.call("POST document_versions")[3] == {"document_id": DOC, "declared_version": "2026-a", "parser_policy_version": "forms-v1"}
    assert db.call("GET document_versions")[2] == {"document_id": f"eq.{DOC}", "declared_version": "eq.2026-a", "select": "id,effective_from"}
    create = db.call("POST rpc/rag_create_form_template")[3]
    assert create == {
        "p_document_version_id": VER, "p_fill_method": "acroform", "p_page_count": 1,
        "p_extraction_tool_version": fm.extraction_tool_version, "p_value_registry_version": "vr-1",
        "p_fields": json.loads(fm.model_dump_json())["fields"], "p_actor": ACTOR, "p_actor_role": "eventar_staff"}


def test_register_reuses_an_existing_document_and_version(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**{"GET documents": (200, [{"id": DOC, "body_id": BODY, "family": "template_form"}]),
                        "GET document_versions": (200, [{"id": VER}])})
    env(db)
    assert run(argv, capsys)[0] == 0
    assert "POST documents" not in db.names() and "POST document_versions" not in db.names()


@pytest.mark.parametrize(
    "routes",
    [
        {"GET accrediting_bodies": (200, [])},
        {"GET accrediting_bodies": (200, [{"id": BODY}, {"id": OTHER_BODY}])},
        {"GET documents": (200, [{"id": DOC, "body_id": OTHER_BODY, "family": "template_form"}])},
        {"GET documents": (200, [{"id": DOC, "body_id": BODY, "family": "body_rule_source"}])},
        {"GET documents": (200, [{"id": DOC, "body_id": BODY, "family": "template_form"}]),
         "GET document_versions": (200, [{"id": VER}, {"id": R1}])},
    ],
)
def test_register_refusals_exit_1_and_create_nothing(env, tmp_path, capsys, routes):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**routes)
    env(db)
    assert run(argv, capsys)[0] == 1
    assert "POST rpc/rag_create_form_template" not in db.names()


def test_register_input_errors_exit_1_before_any_database_call(env, tmp_path, capsys):
    argv, fm, pdf = register_fixture(tmp_path)
    db = register_db()
    env(db)
    mp = Path(argv[argv.index("--map") + 1])
    mp.write_text("{}")
    assert run(argv, capsys)[0] == 1  # not a FieldMap
    mp.write_text(fm.model_dump_json())
    pdf.write_bytes(pdf.read_bytes() + b"\n%altered")
    assert run(argv, capsys)[0] == 1  # hash mismatch
    pdf.write_bytes(pdf_bytes())
    assert run([*argv, "--supersedes", "not-a-uuid"], capsys)[0] == 1
    assert run(argv[:-2], capsys)[0] == 1  # argument error: no --declared-version
    assert db.calls == []


@pytest.mark.parametrize("flag, value", [("--body", " "), ("--declared-version", "  ")])
def test_register_blank_body_or_version_exits_1_without_a_call(env, tmp_path, capsys, flag, value):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db()
    env(db)
    argv[argv.index(flag) + 1] = value
    code, _, err = run(argv, capsys)
    assert code == 1 and "must not be blank" in err and db.calls == []


def test_register_supersedes_exits_3_when_the_old_form_cannot_be_read_after_linking(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**{"POST rpc/rag_link_form_revision": (200, R2), "GET form_templates": (200, [])})
    env(db)
    code, out, err = run([*argv, "--supersedes", T_OLD], capsys)
    assert code == 3 and out == "" and "run the same command again" in err
    assert "POST rpc/rag_create_form_template" not in db.names()


def test_register_supersedes_runs_version_link_template_in_order(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)

    def templates(params, body):
        if "map_status" in params:
            return 200, [{"id": R1, "document_versions": {"document_id": D_OLD}}]
        return 200, [{"document_versions": {"document_id": D_OLD}}]

    db = register_db(**{"POST rpc/rag_link_form_revision": (200, R2), "GET form_templates": templates})
    env(db)
    code, out, err = run([*argv, "--supersedes", T_OLD], capsys)
    assert code == 0 and out == T_NEW + "\n"
    assert db.names() == ["GET accrediting_bodies", "GET documents", "POST documents", "GET document_versions",
                          "POST document_versions", "POST rpc/rag_link_form_revision", "GET form_templates",
                          "GET form_templates", "POST rpc/rag_create_form_template"]
    assert db.call("POST rpc/rag_link_form_revision")[3] == {
        "p_document_version_id": VER, "p_superseded_template_id": T_OLD, "p_actor": ACTOR, "p_actor_role": "eventar_staff"}
    reads = [c for c in db.calls if c[1].endswith("form_templates")]
    assert reads[0][2] == {"id": f"eq.{T_OLD}", "select": "document_versions(document_id)"}
    assert reads[1][2] == {"map_status": "eq.approved", "select": "id,document_versions!inner(document_id)",
                           "document_versions.document_id": f"eq.{D_OLD}"}
    assert jlines(err) == [{"code": "superseded_form", "document_id": D_OLD, "approved_template_ids": [R1]}]


def test_register_link_error_exits_3_and_creates_no_template(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**{"POST rpc/rag_link_form_revision": (400, {"message": "cannot link", "details": "SECRET-DETAIL"})})
    env(db)
    code, out, err = run([*argv, "--supersedes", T_OLD], capsys)
    assert code == 3 and out == "" and "cannot link" in err and "SECRET-DETAIL" not in err
    assert "POST rpc/rag_create_form_template" not in db.names()


# ---------------------------------------------------------------- the other commands

def test_approve_document_looks_up_the_version(env, capsys):
    db = Db(**{"GET form_templates": (200, [{"document_version_id": VER}]), "POST rpc/rag_record_document_approval": (200, R1)})
    env(db)
    code, out, _ = run(["approve-document", "--template-id", T_OLD, "--basis", "checked the PDF"], capsys)
    assert (code, out) == (0, "")
    assert db.call("GET form_templates")[2] == {"id": f"eq.{T_OLD}", "select": "document_version_id"}
    assert db.call("POST rpc/rag_record_document_approval")[3] == {
        "p_document_version_id": VER, "p_approval_status": "approved", "p_approval_basis": "checked the PDF",
        "p_actor": ACTOR, "p_actor_role": "eventar_staff"}


@pytest.mark.parametrize("cmd", [["approve-document", "--basis", "x"], ["show"]])
def test_unknown_template_exits_1(env, capsys, cmd):
    db = Db(**{"GET form_templates": (200, [])})
    env(db)
    code, _, err = run([cmd[0], "--template-id", T_OLD, *cmd[1:]], capsys)
    assert code == 1 and "not found" in err
    assert not any(n.startswith("POST") for n in db.names())


def show_db(**over):
    row = {
        "id": T_OLD, "map_status": "draft",
        "document_versions": {"id": VER, "document_id": D_OLD, "review_status": "approved", "declared_version": "v1",
                              "effective_from": "2026-01-01", "effective_to": None, "documents": {"source_filename": "f.pdf"}},
        "form_fields": [
            {"id": R1, "ordinal": 2, "field_key": "b", "label_text": "B", "field_type": "text", "value_source": "attendee_entered",
             "needs_citation": True, "review_status": "pending",
             "form_field_citations": [{"id": "z", "chunk_id": V2, "quote": "q1", "review_status": "pending"},
                                      {"id": "a", "chunk_id": V1, "quote": "q2", "review_status": "approved"}]},
            {"id": R2, "ordinal": 1, "field_key": "a", "label_text": "A", "field_type": "date", "value_source": "event.title",
             "needs_citation": False, "review_status": "approved", "form_field_citations": []},
        ],
    }
    link = {"id": R1,
            "new": {"document_id": D_NEW, "declared_version": "2", "documents": {"source_filename": "new.pdf"}},
            "old": {"document_id": D_OLD, "declared_version": "1", "documents": {"source_filename": "f.pdf"}}}

    def templates(params, body):
        if "document_versions.document_id" in params:  # the main row read has an id filter; the others filter on a document
            wanted = params["document_versions.document_id"].removeprefix("eq.")
            return 200, [{"id": T_NEW}] if wanted == D_NEW else [{"id": T_OLD}]
        return 200, [row]

    routes = {
        "GET form_templates": templates,
        "GET document_versions": (200, [{"id": V1}, {"id": V2}]),
        "GET document_relationships": (200, [link]),
        "GET document_approvals": (200, [{"approval_status": "approved"}]),
    }
    routes.update(over)
    return Db(**routes)


def test_show_prints_the_planned_shape_in_order(env, capsys):
    db = show_db()
    env(db)
    code, out, _ = run(["show", "--template-id", T_OLD], capsys)
    assert code == 0
    data = json.loads(out)
    assert list(data) == ["template_id", "map_status", "document_review_status", "source_filename", "declared_version",
                          "effective_from", "effective_to", "approved_template_ids", "links", "fields"]
    assert (data["template_id"], data["document_review_status"], data["source_filename"], data["declared_version"]) == (T_OLD, "approved", "f.pdf", "v1")
    assert (data["effective_from"], data["effective_to"]) == ("2026-01-01", None)
    assert [f["field_key"] for f in data["fields"]] == ["a", "b"]
    assert list(data["fields"][0]) == ["id", "ordinal", "field_key", "label_text", "field_type", "value_source",
                                       "needs_citation", "review_status", "citations"]
    assert [c["id"] for c in data["fields"][1]["citations"]] == ["a", "z"]
    assert list(data["fields"][1]["citations"][0]) == ["id", "chunk_id", "quote", "review_status"]
    assert db.call("GET form_templates")[2]["select"] == (
        "id,map_status,document_versions(id,document_id,review_status,declared_version,effective_from,effective_to,documents(source_filename)),"
        "form_fields(id,ordinal,field_key,label_text,field_type,value_source,needs_citation,review_status,"
        "form_field_citations(id,chunk_id,quote,review_status))")


def test_show_lists_the_approved_map_of_the_document_and_of_each_linked_form(env, capsys):
    db = show_db()
    env(db)
    data = json.loads(run(["show", "--template-id", T_OLD], capsys)[1])
    assert data["approved_template_ids"] == [T_OLD]
    assert data["links"] == [{
        "relation": "replaced_by", "file": "new.pdf", "version": "2", "document_id": D_NEW, "approved_template_ids": [T_NEW]}]
    approved_reads = [c for c in db.calls if c[0] == "GET" and c[1].endswith("form_templates") and c[2].get("map_status")]
    assert [c[2]["map_status"] for c in approved_reads] == ["eq.approved", "eq.approved"]
    rel = db.call("GET document_relationships")[2]
    assert rel["relationship_type"] == "eq.supersedes" and rel["or"] == (
        f"(source_document_version_id.in.({V1},{V2}),target_document_version_id.in.({V1},{V2}))")


def test_show_names_the_direction_of_a_link_to_an_older_form(env, capsys):
    link = {"id": R1,
            "new": {"document_id": D_OLD, "declared_version": "1", "documents": {"source_filename": "f.pdf"}},
            "old": {"document_id": D_NEW, "declared_version": "0", "documents": {"source_filename": "older.pdf"}}}
    db = show_db(**{"GET document_relationships": (200, [link])})
    env(db)
    data = json.loads(run(["show", "--template-id", T_OLD], capsys)[1])
    assert data["links"] == [{"relation": "replaces", "file": "older.pdf", "version": "0", "document_id": D_NEW,
                              "approved_template_ids": [T_NEW]}]


def test_show_with_no_links_makes_no_further_template_reads(env, capsys):
    db = show_db(**{"GET document_relationships": (200, [])})
    env(db)
    data = json.loads(run(["show", "--template-id", T_OLD], capsys)[1])
    assert data["links"] == [] and data["approved_template_ids"] == [T_OLD]
    assert db.names().count("GET form_templates") == 2


def test_show_read_failure_exits_3_and_prints_nothing(env, capsys):
    db = show_db(**{"GET document_relationships": (500, {"message": "boom"})})
    env(db)
    code, out, err = run(["show", "--template-id", T_OLD], capsys)
    assert (code, out) == (3, "") and "boom" in err


def test_show_unknown_template_exits_1_after_one_read(env, capsys):
    db = show_db(**{"GET form_templates": (200, [])})
    env(db)
    code, _, err = run(["show", "--template-id", T_OLD], capsys)
    assert code == 1 and "template not found" in err and db.names() == ["GET form_templates"]


def test_review_sends_the_four_arguments(env, capsys):
    db = Db(**{"POST rpc/rag_review_form_item": (200, None)})
    env(db)
    assert run(["review", "--item", "field", "--id", R1, "--decision", "rejected"], capsys)[0] == 0
    assert db.call("POST rpc/rag_review_form_item")[3] == {
        "p_item_kind": "field", "p_item_id": R1, "p_decision": "rejected", "p_actor": ACTOR, "p_actor_role": "eventar_staff"}
    assert run(["review", "--item", "citation", "--id", "nope", "--decision", "approved"], capsys)[0] == 1
    assert run(["review", "--item", "citation", "--id", R2, "--decision", "approved"], capsys)[0] == 0
    assert db.calls[-1][3]["p_item_kind"] == "citation"


def test_approve_prints_only_the_hash(env, capsys):
    db = Db(**{"POST rpc/rag_approve_form_map": (200, "ab" * 32)})
    env(db)
    code, out, err = run(["approve", "--template-id", T_OLD], capsys)
    assert (code, out, err) == (0, "ab" * 32 + "\n", "")
    assert db.call("POST rpc/rag_approve_form_map")[3] == {"p_template_id": T_OLD, "p_actor": ACTOR, "p_actor_role": "eventar_staff"}


def test_function_error_prints_the_message_field_only(env, capsys):
    db = Db(**{"POST rpc/rag_approve_form_map": (400, {"message": "template map has an unreviewed field",
                                                       "details": "SECRET", "hint": "SECRET", "code": "P0001"})})
    env(db)
    code, out, err = run(["approve", "--template-id", T_OLD], capsys)
    assert code == 3 and out == "" and "unreviewed field" in err and "SECRET" not in err and "P0001" not in err


def test_transport_error_exits_3(env, capsys):
    def boom(request):
        raise httpx.ConnectError("refused", request=request)

    env(boom)
    code, _, err = run(["approve", "--template-id", T_OLD], capsys)
    assert code == 3 and "database unreachable" in err


# ---------------------------------------------------------------- unlink and retire

def links_db(**over):
    def relationships(params, body):
        return 200, [{"id": R1, "new": {"declared_version": "2", "documents": {"source_filename": "new.pdf"}},
                      "old": {"declared_version": "1", "documents": {"source_filename": "old.pdf"}}}]

    routes = {
        "GET form_templates": (200, [{"document_versions": {"document_id": D_OLD}}]),
        "GET document_versions": (200, [{"id": V1}, {"id": V2}]),
        "GET document_relationships": relationships,
        "POST rpc/rag_unlink_form_revision": (200, [R1]),
    }
    routes.update(over)
    return Db(**routes)


def test_unlink_reads_then_calls_then_reports(env, capsys):
    db = links_db()
    env(db)
    code, out, err = run(["unlink", "--template-id", T_OLD, "--reason", "wrong link"], capsys)
    assert (code, out) == (0, "")
    assert db.names() == ["GET form_templates", "GET document_versions", "GET document_relationships", "POST rpc/rag_unlink_form_revision"]
    assert db.call("GET form_templates")[2] == {"id": f"eq.{T_OLD}", "select": "document_versions(document_id)"}
    assert db.call("GET document_versions")[2] == {"document_id": f"eq.{D_OLD}", "select": "id"}
    rel = db.call("GET document_relationships")[2]
    assert rel["relationship_type"] == "eq.supersedes" and rel["target_document_version_id"] == f"in.({V1},{V2})"
    assert rel["select"] == ("id,new:document_versions!source_document_version_id(declared_version,documents(source_filename)),"
                             "old:document_versions!target_document_version_id(declared_version,documents(source_filename))")
    assert db.call("POST rpc/rag_unlink_form_revision")[3] == {
        "p_superseded_template_id": T_OLD, "p_reason": "wrong link", "p_actor": ACTOR, "p_actor_role": "eventar_staff"}
    assert jlines(err) == [{"code": "unlinked", "new_file": "new.pdf", "new_version": "2", "old_file": "old.pdf", "old_version": "1"}]


def test_unlink_with_no_template_row_skips_the_other_reads_and_still_calls(env, capsys):
    db = links_db(**{"GET form_templates": (200, []), "POST rpc/rag_unlink_form_revision": (400, {"message": "the form has no revision to unlink"})})
    env(db)
    code, _, err = run(["unlink", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert db.names() == ["GET form_templates", "POST rpc/rag_unlink_form_revision"]
    assert code == 3 and "no revision to unlink" in err


def test_unlink_read_failure_exits_3_without_the_call(env, capsys):
    db = links_db(**{"GET document_relationships": (500, {"message": "read broke"})})
    env(db)
    code, _, err = run(["unlink", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 3 and "read broke" in err and "POST rpc/rag_unlink_form_revision" not in db.names()


def test_unlink_input_errors_make_no_database_call(env, capsys):
    db = links_db()
    env(db)
    assert run(["unlink", "--template-id", "nope", "--reason", "r"], capsys)[0] == 1
    assert run(["unlink", "--template-id", T_OLD], capsys)[0] == 1
    assert db.calls == []


def test_unlink_function_error_prints_no_unlinked_line(env, capsys):
    db = links_db(**{"POST rpc/rag_unlink_form_revision": (400, {"message": "refused"})})
    env(db)
    code, out, err = run(["unlink", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 3 and out == "" and jlines(err) == []


def test_unlink_one_line_per_returned_id(env, capsys):
    db = links_db(**{"POST rpc/rag_unlink_form_revision": (200, [R1, R1])})
    env(db)
    _, _, err = run(["unlink", "--template-id", T_OLD, "--reason", "r"], capsys)
    expected = {"code": "unlinked", "new_file": "new.pdf", "new_version": "2", "old_file": "old.pdf", "old_version": "1"}
    assert jlines(err) == [expected, expected]


def test_unlink_non_list_answer_exits_3(env, capsys):
    db = links_db(**{"POST rpc/rag_unlink_form_revision": (200, None)})
    env(db)
    code, out, err = run(["unlink", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 3 and out == "" and "unexpected response" in err


def retire_db(**over):
    routes = {
        "GET form_templates": (200, [{"document_versions": {"declared_version": "v9", "documents": {"source_filename": "f.pdf"}}}]),
        "POST rpc/rag_retire_form_map": (200, None),
    }
    routes.update(over)
    return Db(**routes)


def test_retire_reads_calls_and_reports(env, capsys):
    db = retire_db()
    env(db)
    code, out, err = run(["retire", "--template-id", T_OLD, "--reason", "withdrawn"], capsys)
    assert (code, out) == (0, "")
    assert db.names() == ["GET form_templates", "POST rpc/rag_retire_form_map"]
    assert db.call("GET form_templates")[2] == {"id": f"eq.{T_OLD}", "select": "document_versions(declared_version,documents(source_filename))"}
    assert db.call("POST rpc/rag_retire_form_map")[3] == {
        "p_template_id": T_OLD, "p_reason": "withdrawn", "p_actor": ACTOR, "p_actor_role": "eventar_staff"}
    assert jlines(err) == [{"code": "retired", "template_id": T_OLD, "file": "f.pdf", "version": "v9"}]


def test_retire_without_a_row_still_calls_the_function(env, capsys):
    db = retire_db(**{"GET form_templates": (200, []), "POST rpc/rag_retire_form_map": (400, {"message": "template not found"})})
    env(db)
    code, _, err = run(["retire", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 3 and "template not found" in err and "POST rpc/rag_retire_form_map" in db.names()


def test_retire_read_failure_exits_3_without_the_call(env, capsys):
    db = retire_db(**{"GET form_templates": (500, {"message": "read broke"})})
    env(db)
    assert run(["retire", "--template-id", T_OLD, "--reason", "r"], capsys)[0] == 3
    assert "POST rpc/rag_retire_form_map" not in db.names()


def test_retire_blank_reason_reaches_the_function_and_missing_reason_does_not(env, capsys):
    db = retire_db(**{"POST rpc/rag_retire_form_map": (400, {"message": "reason is required"})})
    env(db)
    assert run(["retire", "--template-id", T_OLD], capsys)[0] == 1
    assert run(["retire", "--template-id", "nope", "--reason", "r"], capsys)[0] == 1
    assert db.calls == []
    code, _, err = run(["retire", "--template-id", T_OLD, "--reason", ""], capsys)
    assert code == 3 and "reason is required" in err


def test_retire_function_error_prints_no_retired_line(env, capsys):
    db = retire_db(**{"POST rpc/rag_retire_form_map": (400, {"message": "template map is not approved"})})
    env(db)
    code, _, err = run(["retire", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 3 and jlines(err) == []


# ---- review round

def test_extract_refuses_to_overwrite_its_own_input(tmp_path, capsys):
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(pdf_bytes())
    before = pdf.read_bytes()
    code, _, err = run(["extract", "--pdf", str(pdf), "--fill-method", "acroform", "--out", str(pdf)], capsys)
    assert code == 1 and "--out must not be --pdf" in err and pdf.read_bytes() == before


def test_extract_error_prints_one_line_with_the_action_and_no_pypdf_log(tmp_path):
    pdf = tmp_path / "t.pdf"
    pdf.write_bytes(b"hello")
    result = subprocess.run(
        [sys.executable, "-m", "rag_api.worker.forms", "extract", "--pdf", str(pdf), "--fill-method", "acroform", "--out", str(tmp_path / "m.json")],
        capture_output=True, text=True, env={"PYTHONPATH": SRC},
    )
    lines = result.stderr.splitlines()
    assert result.returncode == 1 and len(lines) == 1 and lines[0].startswith("unreadable_pdf: ") and "publisher" in lines[0]


def test_not_authorised_message_says_to_sign_in_again(env, capsys, monkeypatch):
    env(Db())
    monkeypatch.setattr("rag_api.auth.tokens.verify_token", lambda t: (_ for _ in ()).throw(NotAuthorised("TOKEN_INVALID")))
    code, _, err = run(["approve", "--template-id", T_OLD], capsys)
    assert code == 2 and "sign in again" in err.lower()


def test_body_with_filter_characters_stays_one_literal_value(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db()
    env(db)
    argv[argv.index("--body") + 1] = "A&B,(c)#x"
    run(argv, capsys)
    assert db.call("GET accrediting_bodies")[2] == {"short_name": "eq.A&B,(c)#x", "select": "id"}


def test_a_non_json_success_body_exits_3(env, capsys):
    env(lambda request: httpx.Response(200, content=b"<html>proxy</html>"))
    code, out, err = run(["show", "--template-id", T_OLD], capsys)
    assert code == 3 and out == "" and "Traceback" not in err


def test_register_exits_3_when_the_template_id_is_not_returned(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    env(register_db(**{"POST rpc/rag_create_form_template": (200, None)}))
    code, out, err = run(argv, capsys)
    assert code == 3 and out == "" and "unexpected response" in err


def test_superseded_form_line_lists_approved_ids_sorted(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)

    def templates(params, body):
        if "map_status" in params:
            return 200, [{"id": R2}, {"id": R1}]
        return 200, [{"document_versions": {"document_id": D_OLD}}]

    env(register_db(**{"POST rpc/rag_link_form_revision": (200, R2), "GET form_templates": templates}))
    _, _, err = run([*argv, "--supersedes", T_OLD], capsys)
    assert jlines(err)[0]["approved_template_ids"] == sorted([R1, R2])


def test_extract_refuses_out_equal_spec_and_reads_spec_as_utf8(tmp_path, capsys):
    pdf, spec = tmp_path / "t.pdf", tmp_path / "s.json"
    pdf.write_bytes(pdf_bytes())
    spec.write_text(json.dumps([{
        "field_key": "n", "pdf_field_name": None, "page": 1, "rect": {"x": 1, "y": 1, "w": 5, "h": 5},
        "label_text": "姓名", "field_type": "text", "required": True, "condition": None, "value_source": "attendee_entered"}],
        ensure_ascii=False), encoding="utf-8")
    code, _, err = run(["extract", "--pdf", str(pdf), "--fill-method", "overlay", "--spec", str(spec), "--out", str(spec)], capsys)
    assert code == 1 and "--out must not be --spec" in err
    out = tmp_path / "m.json"
    assert run(["extract", "--pdf", str(pdf), "--fill-method", "overlay", "--spec", str(spec), "--out", str(out)], capsys)[0] == 0
    assert json.loads(out.read_text(encoding="utf-8"))["fields"][0]["label_text"] == "姓名"


# ---------------------------------------------------------------- withdraw-document, cite, effective-from

def withdraw_db(**over):
    routes = {
        "GET form_templates": (200, [{"document_version_id": VER, "map_status": "approved",
                                      "document_versions": {"declared_version": "v9", "documents": {"source_filename": "f.pdf"}}}]),
        "POST rpc/rag_record_document_approval": (200, R1),
    }
    routes.update(over)
    return Db(**routes)


def test_withdraw_document_records_the_withdrawal_and_says_the_map_is_still_approved(env, capsys):
    db = withdraw_db()
    env(db)
    code, out, err = run(["withdraw-document", "--template-id", T_OLD, "--reason", "publisher withdrew it"], capsys)
    assert (code, out) == (0, "")
    assert db.names() == ["GET form_templates", "POST rpc/rag_record_document_approval"]
    assert db.call("POST rpc/rag_record_document_approval")[3] == {
        "p_document_version_id": VER, "p_approval_status": "withdrawn", "p_approval_basis": "publisher withdrew it",
        "p_actor": ACTOR, "p_actor_role": "eventar_staff"}
    assert jlines(err) == [{"code": "withdrawn", "template_id": T_OLD, "file": "f.pdf", "version": "v9", "map_status": "approved"}]
    assert "Run retire for it" in err


def test_withdraw_document_unknown_template_exits_1_without_the_call(env, capsys):
    db = withdraw_db(**{"GET form_templates": (200, [])})
    env(db)
    code, _, err = run(["withdraw-document", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 1 and "template not found" in err and db.names() == ["GET form_templates"]


@pytest.mark.parametrize("argv", [["--template-id", "nope", "--reason", "r"], ["--template-id", T_OLD], ["--reason", "r"]])
def test_withdraw_document_argument_errors_make_no_call(env, capsys, argv):
    db = withdraw_db()
    env(db)
    assert run(["withdraw-document", *argv], capsys)[0] == 1 and db.calls == []


def test_withdraw_document_function_error_prints_no_line(env, capsys):
    db = withdraw_db(**{"POST rpc/rag_record_document_approval": (400, {"message": "document version not found"})})
    env(db)
    code, _, err = run(["withdraw-document", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 3 and "document version not found" in err and jlines(err) == []


def test_cite_adds_a_staff_citation_and_prints_its_id(env, capsys):
    db = Db(**{"POST rpc/rag_add_form_field_citation": (200, R2)})
    env(db)
    code, out, err = run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "a verbatim sentence"], capsys)
    assert (code, out, err) == (0, R2 + "\n", "")
    assert db.call("POST rpc/rag_add_form_field_citation")[3] == {
        "p_field_id": R1, "p_chunk_id": V1, "p_quote": "a verbatim sentence", "p_proposed_by_kind": "staff",
        "p_actor": ACTOR, "p_actor_role": "eventar_staff"}


@pytest.mark.parametrize("argv", [
    ["--field-id", "nope", "--chunk-id", V1, "--quote", "q"], ["--field-id", R1, "--chunk-id", "nope", "--quote", "q"],
    ["--field-id", R1, "--chunk-id", V1], ["--chunk-id", V1, "--quote", "q"]])
def test_cite_argument_errors_make_no_call(env, capsys, argv):
    db = Db()
    env(db)
    assert run(["cite", *argv], capsys)[0] == 1 and db.calls == []


def test_cite_refusal_exits_3_with_the_message_and_prints_no_id(env, capsys):
    db = Db(**{"POST rpc/rag_add_form_field_citation": (400, {"message": "quote is not verbatim in the chunk"})})
    env(db)
    code, out, err = run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "q"], capsys)
    assert (code, out) == (3, "") and "not verbatim" in err


def test_cite_non_string_answer_exits_3(env, capsys):
    db = Db(**{"POST rpc/rag_add_form_field_citation": (200, None)})
    env(db)
    code, out, err = run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "q"], capsys)
    assert (code, out) == (3, "") and "unexpected response" in err


def test_register_effective_from_goes_on_a_new_version(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db()
    env(db)
    assert run([*argv, "--effective-from", "2026-03-01"], capsys)[0] == 0
    assert db.call("POST document_versions")[3] == {
        "document_id": DOC, "declared_version": "2026-a", "parser_policy_version": "forms-v1", "effective_from": "2026-03-01"}


@pytest.mark.parametrize("value", ["2026-3-1", "next week", "2026-02-30", "", "20260301", "2026-W09-1"])
def test_register_effective_from_must_be_an_iso_date(env, tmp_path, capsys, value):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db()
    env(db)
    code, _, err = run([*argv, "--effective-from", value], capsys)
    assert code == 1 and "--effective-from" in err and db.calls == []


def test_register_effective_from_matching_an_existing_version_is_accepted(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**{"GET documents": (200, [{"id": DOC, "body_id": BODY, "family": "template_form"}]),
                        "GET document_versions": (200, [{"id": VER, "effective_from": "2026-03-01"}])})
    env(db)
    assert run([*argv, "--effective-from", "2026-03-01"], capsys)[0] == 0
    assert "POST document_versions" not in db.names()


@pytest.mark.parametrize("stored", ["2026-04-01"])
def test_register_effective_from_differing_from_an_existing_version_exits_1_and_creates_nothing(env, tmp_path, capsys, stored):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**{"GET documents": (200, [{"id": DOC, "body_id": BODY, "family": "template_form"}]),
                        "GET document_versions": (200, [{"id": VER, "effective_from": stored}])})
    env(db)
    code, _, err = run([*argv, "--effective-from", "2026-03-01"], capsys)
    assert code == 1 and "2026-03-01" in err and "2026-04-01" in err and "already registered" in err
    assert not any(n.startswith(("POST", "PATCH")) for n in db.names())


@pytest.mark.parametrize("reason", ["", "  \n\t "])
def test_withdraw_document_blank_reason_exits_1_without_a_call(env, capsys, reason):
    db = withdraw_db()
    env(db)
    code, _, err = run(["withdraw-document", "--template-id", T_OLD, "--reason", reason], capsys)
    assert code == 1 and "--reason must not be blank" in err and db.calls == []


def test_withdraw_document_of_a_draft_map_prints_no_retire_hint(env, capsys):
    db = withdraw_db(**{"GET form_templates": (200, [{"document_version_id": VER, "map_status": "draft", "document_versions": {}}])})
    env(db)
    code, _, err = run(["withdraw-document", "--template-id", T_OLD, "--reason", "r"], capsys)
    assert code == 0 and "retire" not in err and jlines(err)[0]["map_status"] == "draft"


@pytest.mark.parametrize("quote", ["", "   "])
def test_cite_blank_quote_exits_1_without_a_call(env, capsys, quote):
    db = Db()
    env(db)
    code, _, err = run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", quote], capsys)
    assert code == 1 and "--quote must not be blank" in err and db.calls == []


def test_show_sorts_approved_ids_and_links(env, capsys):
    second = {"id": "00000000-0000-4000-8000-000000000001",
              "new": {"document_id": D_NEW, "declared_version": "3", "documents": {"source_filename": "a.pdf"}},
              "old": {"document_id": D_OLD, "declared_version": "1", "documents": {"source_filename": "f.pdf"}}}
    first = {"id": "ffffffff-0000-4000-8000-000000000001", **{k: second[k] for k in ("new", "old")}}
    db = show_db(**{"GET document_relationships": (200, [first, second]),
                    "GET form_templates": lambda params, body: (200, [{"id": "c"}, {"id": "a"}, {"id": "b"}]) if "map_status" in params else show_db().routes[("GET", "/rest/v1/form_templates")](params, body)})
    env(db)
    data = json.loads(run(["show", "--template-id", T_OLD], capsys)[1])
    assert data["approved_template_ids"] == ["a", "b", "c"]
    assert [link["approved_template_ids"] for link in data["links"]] == [["a", "b", "c"]] * 2
    reads = [c[2]["or"] for c in db.calls if c[1].endswith("document_relationships")]
    assert len(reads) == 1


def test_show_order_of_links_follows_the_relationship_id(env, capsys):
    mk = lambda i, name: {"id": i, "new": {"document_id": D_NEW, "declared_version": "9", "documents": {"source_filename": name}},
                          "old": {"document_id": D_OLD, "declared_version": "1", "documents": {"source_filename": "f.pdf"}}}
    db = show_db(**{"GET document_relationships": (200, [mk("b0", "second.pdf"), mk("a0", "first.pdf")])})
    env(db)
    data = json.loads(run(["show", "--template-id", T_OLD], capsys)[1])
    assert [link["file"] for link in data["links"]] == ["first.pdf", "second.pdf"]


def test_show_of_a_document_with_no_versions_reads_no_links(env, capsys):
    db = show_db(**{"GET document_versions": (200, [])})
    env(db)
    data = json.loads(run(["show", "--template-id", T_OLD], capsys)[1])
    assert data["links"] == [] and "GET document_relationships" not in db.names()


def test_show_says_withdrawn_when_the_latest_approval_row_is_a_withdrawal(env, capsys):
    row = {**show_db().routes[("GET", "/rest/v1/form_templates")]({}, None)[1][0]}
    row["document_versions"] = {**row["document_versions"], "review_status": "pending"}
    db = show_db(**{"GET form_templates": lambda params, body: (200, [row]) if "id" in params else (200, []),
                    "GET document_approvals": (200, [{"approval_status": "withdrawn"}])})
    env(db)
    data = json.loads(run(["show", "--template-id", T_OLD], capsys)[1])
    assert data["document_review_status"] == "withdrawn"
    read = db.call("GET document_approvals")[2]
    assert read == {"document_version_id": f"eq.{VER}", "select": "approval_status", "order": "created_at.desc,id.desc", "limit": "1"}


@pytest.mark.parametrize("rows, status", [([], "approved"), ([{"approval_status": "approved"}], "approved"), ([{"approval_status": "rejected"}], "approved")])
def test_show_keeps_the_stored_status_unless_the_latest_row_withdrew(env, capsys, rows, status):
    db = show_db(**{"GET document_approvals": (200, rows)})
    env(db)
    assert json.loads(run(["show", "--template-id", T_OLD], capsys)[1])["document_review_status"] == status


def test_cite_quote_over_240_characters_exits_1_without_a_call(env, capsys):
    db = Db()
    env(db)
    assert run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "x" * 240], capsys)[0] == 3  # 240 reaches the function (route missing: 500 -> 3)
    db2 = Db()
    env(db2)
    code, _, err = run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "x" * 241], capsys)
    assert code == 1 and "the limit is 240" in err and db2.calls == []


def test_register_effective_from_sets_a_missing_date_on_an_existing_version(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**{"GET documents": (200, [{"id": DOC, "body_id": BODY, "family": "template_form"}]),
                        "GET document_versions": (200, [{"id": VER, "effective_from": None}]),
                        "PATCH document_versions": (200, [{"id": VER}])})
    env(db)
    assert run([*argv, "--effective-from", "2026-03-01"], capsys)[0] == 0
    method, path, params, body = db.call("PATCH document_versions")
    assert params == {"id": f"eq.{VER}", "effective_from": "is.null"} and body == {"effective_from": "2026-03-01"}
    assert db.names().index("PATCH document_versions") < db.names().index("POST rpc/rag_create_form_template")


def test_register_effective_from_lost_race_exits_3_and_creates_no_template(env, tmp_path, capsys):
    argv, _, _ = register_fixture(tmp_path)
    db = register_db(**{"GET documents": (200, [{"id": DOC, "body_id": BODY, "family": "template_form"}]),
                        "GET document_versions": (200, [{"id": VER, "effective_from": None}]),
                        "PATCH document_versions": (200, [])})
    env(db)
    code, _, err = run([*argv, "--effective-from", "2026-03-01"], capsys)
    assert code == 3 and "run the same command again" in err and "POST rpc/rag_create_form_template" not in db.names()


# ---------------------------------------------------------------- suggest, cite --retrieval-query-id (B9-F4-A)

Q1 = "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee"


def passage(n, text=None, **over):
    return {"document_version_id": VER, "source_title": f"Guide {n}", "source_type": "body_rule_source",
            "declared_version": "2026-28", "effective_from": None, "effective_to": None,
            "chunk_id": f"{n:08d}-0000-4000-8000-000000000000", "content_sha256": "d" * 64,
            "source_location": {"page_start": n + 1, "page_end": n + 1, "section_path": ["6", "6.1"]},
            "text": text if text is not None else f"Rule {n} says something.\nIt continues on a second line.", **over}


def answer(results=(), status="pass", reasons=()):
    return {"query_id": Q1, "status": status, "gate_reason_codes": list(reasons), "resolved_scope": {},
            "results": list(results), "pipeline_versions": {}}


@pytest.fixture
def api(monkeypatch):
    """Replaces httpx.post for /retrieve. api.reply is an httpx.Response or an exception to raise."""
    class Api:
        reply = httpx.Response(200, json=answer([passage(n) for n in range(1, 8)]))
        calls = []

    def post(url, **kwargs):
        Api.calls.append((url, kwargs))
        if isinstance(Api.reply, Exception):
            raise Api.reply
        return Api.reply

    Api.calls = []
    monkeypatch.setattr("rag_api.worker.forms.httpx", types.SimpleNamespace(post=post, HTTPError=httpx.HTTPError))
    monkeypatch.delenv("RAG_API_URL", raising=False)
    return Api


def field_db(label="Cycle length"):
    return Db(**{"GET form_fields": (200, [{"label_text": label}] if label is not None else [])})


def test_suggest_prints_the_trace_id_then_five_passages_and_posts_the_label(env, api, capsys):
    db = field_db()
    env(db)
    code, out, err = run(["suggest", "--field-id", R1], capsys)
    lines = out.splitlines()
    assert code == 0 and lines[0] == Q1
    assert len([ln for ln in lines if ln[:2] in {"1.", "2.", "3.", "4.", "5.", "6."}]) == 5
    assert "00000001-0000-4000-8000-000000000000" in out and "Guide 1" in out and "2026-28" in out and "page 2" in out and "6 > 6.1" in out
    assert "00000006" not in out
    assert "search results, not answers" in err and TOKEN not in out + err
    assert db.call("GET form_fields")[2]["id"] == f"eq.{R1}"
    url, kwargs = api.calls[0]
    assert url == "http://127.0.0.1:8100/retrieve"
    assert kwargs["json"] == {"query": "Cycle length", "use_case": "rule_lookup", "document_families": ["body_rule_source"]}
    assert kwargs["headers"] == {"Authorization": f"Bearer {TOKEN}"}


def test_suggest_a_matching_line_over_240_characters_is_cut_and_a_fallback_line_too(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([passage(1, text="cycle " + "x" * 300 + "\nsecond"), passage(2, text="y" * 300 + "\nsecond")]))
    env(field_db())
    out = run(["suggest", "--field-id", R1], capsys)[1]
    assert f"quote: 'cycle {'x' * 234}'" in out and "x" * 235 not in out
    assert f"first line (no line holds your words): '{'y' * 240}'" in out and "y" * 241 not in out


def test_suggest_candidate_quote_is_the_line_holding_most_search_words(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([
        passage(1, text="Intro line.\nThe cycle is three years.\nThe cycle length is fixed."),
        passage(2, text="Only a first line here.\nNothing else."),
        passage(3, text="A profession of many parts.\nCycle: 3 years."),
        passage(4, text="Heading\n(a) 90 points per cycle?")]))
    env(field_db("Cycle length?"))
    out = run(["suggest", "--field-id", R1], capsys)[1]
    assert "quote: 'The cycle length is fixed.'" in out  # two words beat one
    assert "first line (no line holds your words): 'Only a first line here.'" in out
    assert "quote: 'Cycle: 3 years.'" in out  # whole words: "of" is not in "profession"; punctuation is ignored
    assert "quote: '(a) 90 points per cycle?'" in out


def test_suggest_common_words_do_not_choose_the_quote(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([passage(1, text="The first line.\nPoints are awarded.")]))
    env(field_db("The points"))
    assert "quote: 'Points are awarded.'" in run(["suggest", "--field-id", R1], capsys)[1]


def test_suggest_prints_the_quote_ready_to_paste_after_quote_flag(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([passage(1, text="A member's \"cycle\" lasts 3 years.")]))
    env(field_db())
    out = run(["suggest", "--field-id", R1], capsys)[1]
    assert "quote: 'A member'\\''s \"cycle\" lasts 3 years.'" in out  # shell single quotes; an inner ' written as '\''


def test_suggest_control_characters_from_the_pdf_never_reach_the_terminal(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([passage(1, text="cycle \x1b[31mred\x00 text", source_title="T\x1bitle")]))
    env(field_db())
    out = run(["suggest", "--field-id", R1], capsys)[1]
    assert "\x1b" not in out and "\x00" not in out and "T\ufffditle" in out


def test_suggest_query_replaces_the_label_and_api_url_is_read(env, api, capsys, monkeypatch):
    monkeypatch.setenv("RAG_API_URL", "http://127.0.0.1:8000/")
    env(field_db())
    assert run(["suggest", "--field-id", R1, "--query", "  minimum points  "], capsys)[0] == 0
    assert api.calls[0][0] == "http://127.0.0.1:8000/retrieve" and api.calls[0][1]["json"]["query"] == "minimum points"


def test_suggest_a_failed_gate_is_a_normal_answer(env, api, capsys):
    api.reply = httpx.Response(200, json=answer(status="fail", reasons=["NO_ELIGIBLE_SOURCE"]))
    env(field_db())
    code, out, err = run(["suggest", "--field-id", R1], capsys)
    assert (code, out) == (0, f"{Q1}\nno passage: NO_ELIGIBLE_SOURCE\n") and "not answers" not in err


def test_suggest_never_lists_passages_of_a_failed_gate(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([passage(1)], status="fail", reasons=["CROSS_ORG_CANDIDATE"]))
    env(field_db())
    code, out, _ = run(["suggest", "--field-id", R1], capsys)
    assert code == 0 and out == f"{Q1}\nno passage: CROSS_ORG_CANDIDATE\n"


@pytest.mark.parametrize("query", ["", "   ", "x" * 501, "a\x00b"])
def test_suggest_bad_query_exits_1_before_any_call(env, api, capsys, query):
    db = field_db()
    env(db)
    assert run(["suggest", "--field-id", R1, "--query", query], capsys)[0] == 1
    assert db.calls == [] and api.calls == []


def test_suggest_unknown_field_exits_1_without_calling_the_api(env, api, capsys):
    env(field_db(label=None))
    code, out, err = run(["suggest", "--field-id", R1], capsys)
    assert (code, out) == (1, "") and "field not found" in err and api.calls == []


def test_suggest_a_label_over_500_characters_asks_for_a_query(env, api, capsys):
    env(field_db(label="x" * 501))
    code, _, err = run(["suggest", "--field-id", R1], capsys)
    assert code == 1 and "--query" in err and api.calls == []


def test_suggest_bad_field_id_makes_no_call(env, api, capsys):
    db = field_db()
    env(db)
    assert run(["suggest", "--field-id", "nope"], capsys)[0] == 1 and db.calls == [] and api.calls == []


@pytest.mark.parametrize("status, error, code, needle", [
    (401, "AUTH_FAILED", 2, "Sign in again"), (403, "NOT_AUTHORISED", 2, "Ask an admin"),
    (503, "AUTH_UNAVAILABLE", 4, "auth service unavailable"), (503, "TRACE_UNAVAILABLE", 3, "TRACE_UNAVAILABLE"),
    (500, None, 3, "HTTP 500")])
def test_suggest_api_errors_use_the_documented_exit_codes(env, api, capsys, status, error, code, needle):
    api.reply = httpx.Response(status, json={"error": error} if error else {})
    env(field_db())
    got, out, err = run(["suggest", "--field-id", R1], capsys)
    assert (got, out) == (code, "") and needle in err and f"HTTP {status}" in err


def test_suggest_api_down_exits_3_and_names_the_url(env, api, capsys):
    api.reply = httpx.ConnectError("refused")
    env(field_db())
    code, out, err = run(["suggest", "--field-id", R1], capsys)
    assert (code, out) == (3, "") and "http://127.0.0.1:8100" in err and "RAG_API_URL" in err


@pytest.mark.parametrize("reply", [httpx.Response(200, text="not json"), httpx.Response(200, json={"status": "pass"}),
                                   httpx.Response(200, json=answer([{"chunk_id": "c"}]))])
def test_suggest_a_malformed_answer_exits_3_and_prints_nothing(env, api, capsys, reply):
    api.reply = reply
    env(field_db())
    code, out, err = run(["suggest", "--field-id", R1], capsys)
    assert (code, out) == (3, "") and "unexpected answer" in err


def test_suggest_without_a_token_exits_2_and_calls_nothing(env, api, capsys, monkeypatch):
    db = field_db()
    env(db)
    monkeypatch.delenv("RAG_STAFF_JWT")
    assert run(["suggest", "--field-id", R1], capsys)[0] == 2 and db.calls == [] and api.calls == []


def test_cite_passes_the_trace_id_when_given_and_only_then(env, capsys):
    db = Db(**{"POST rpc/rag_add_form_field_citation": (200, R2)})
    env(db)
    argv = ["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "q"]
    assert run([*argv, "--retrieval-query-id", Q1], capsys)[0] == 0
    assert db.call("POST rpc/rag_add_form_field_citation")[3]["p_retrieval_query_id"] == Q1
    db.calls.clear()
    assert run(argv, capsys)[0] == 0
    assert "p_retrieval_query_id" not in db.call("POST rpc/rag_add_form_field_citation")[3]


def test_cite_bad_trace_id_makes_no_call(env, capsys):
    db = Db()
    env(db)
    assert run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "q", "--retrieval-query-id", "nope"], capsys)[0] == 1
    assert db.calls == []


def test_cite_a_search_id_the_database_does_not_know_says_what_to_copy(env, capsys):
    db = Db(**{"POST rpc/rag_add_form_field_citation": (409, {
        "message": 'insert or update on table "form_field_citations" violates foreign key constraint "form_field_citations_retrieval_query_id_fkey"'})})
    env(db)
    code, out, err = run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "q", "--retrieval-query-id", Q1], capsys)
    assert (code, out) == (3, "") and "first line suggest printed" in err


def test_cite_other_database_errors_with_a_search_id_keep_their_message(env, capsys):
    db = Db(**{"POST rpc/rag_add_form_field_citation": (400, {"message": "quote is not verbatim in the chunk"})})
    env(db)
    code, _, err = run(["cite", "--field-id", R1, "--chunk-id", V1, "--quote", "q", "--retrieval-query-id", Q1], capsys)
    assert code == 3 and "not verbatim" in err and "suggest printed" not in err


def test_suggest_pass_with_no_results_prints_no_passage(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([], status="pass"))
    env(field_db())
    assert run(["suggest", "--field-id", R1], capsys)[:2] == (0, f"{Q1}\nno passage: no results\n")


def test_suggest_an_error_page_that_is_not_json_still_exits_3(env, api, capsys):
    api.reply = httpx.Response(502, text="<html>bad gateway</html>")
    env(field_db())
    code, out, err = run(["suggest", "--field-id", R1], capsys)
    assert (code, out) == (3, "") and "HTTP 502" in err and "<html>" not in err


@pytest.mark.parametrize("reply", [httpx.Response(401, json={"error": "AUTH_FAILED"}), httpx.ConnectError("refused"),
                                   httpx.Response(200, json={"status": "pass"})])
def test_suggest_failures_never_print_the_token(env, api, capsys, reply):
    api.reply = reply
    env(field_db())
    _, out, err = run(["suggest", "--field-id", R1], capsys)
    assert TOKEN not in out + err


@pytest.mark.parametrize("url", ["localhost:8100", "ftp://host", "http://[bad", "http://api.example.test:8100"])
def test_suggest_refuses_an_unsafe_or_invalid_api_address_before_sending_the_token(env, api, capsys, monkeypatch, url):
    monkeypatch.setenv("RAG_API_URL", url)
    env(field_db())
    code, out, err = run(["suggest", "--field-id", R1], capsys)
    assert (code, out) == (1, "") and "RAG_API_URL" in err and api.calls == []


def test_suggest_https_to_another_host_is_allowed_and_a_password_in_the_address_is_never_printed(env, api, capsys, monkeypatch):
    monkeypatch.setenv("RAG_API_URL", "https://api.example.test")
    env(field_db())
    assert run(["suggest", "--field-id", R1], capsys)[0] == 0 and api.calls[0][0] == "https://api.example.test/retrieve"
    monkeypatch.setenv("RAG_API_URL", "http://user:secretpw@127.0.0.1:8100")
    api.reply = httpx.ConnectError("refused")
    err = run(["suggest", "--field-id", R1], capsys)[2]
    assert "secretpw" not in err and "http://127.0.0.1:8100" in err


def test_suggest_a_blank_field_label_asks_for_a_query(env, api, capsys):
    env(field_db(label="  "))
    code, _, err = run(["suggest", "--field-id", R1], capsys)
    assert code == 1 and "pass --query" in err and api.calls == []


def test_suggest_a_chunk_id_that_is_not_a_uuid_is_a_malformed_answer(env, api, capsys):
    api.reply = httpx.Response(200, json=answer([passage(1, chunk_id="not-a-uuid")]))
    env(field_db())
    assert run(["suggest", "--field-id", R1], capsys)[0] == 3


# ---------------------------------------------------------------- saved sign-in (B9-F4-B)

SAVED = "saved.access.signature"


def saved_session(monkeypatch, expires_in=3000, refresh_status=None):
    import time

    from rag_api.auth import staff_session

    monkeypatch.delenv("RAG_STAFF_JWT")
    staff_session.save({"access_token": SAVED, "refresh_token": "r", "expires_at": int(time.time()) + expires_in})
    if refresh_status:
        monkeypatch.setattr(staff_session, "httpx", types.SimpleNamespace(
            post=lambda url, **kw: httpx.Response(refresh_status, json={}), HTTPError=httpx.HTTPError))


def test_the_saved_sign_in_is_used_when_the_environment_has_no_token(env, api, capsys, monkeypatch):
    seen = []
    db = field_db()
    env(db)
    monkeypatch.setattr("rag_api.auth.tokens.verify_token", lambda t: seen.append(t) or {"sub": ACTOR, "email": "s@example.test"})
    saved_session(monkeypatch)
    assert run(["suggest", "--field-id", R1], capsys)[0] == 0
    assert seen == [SAVED] and api.calls[0][1]["headers"] == {"Authorization": f"Bearer {SAVED}"}


def test_the_environment_token_wins_over_a_saved_sign_in(env, api, capsys, monkeypatch):
    seen = []
    env(field_db())
    monkeypatch.setattr("rag_api.auth.tokens.verify_token", lambda t: seen.append(t) or {"sub": ACTOR, "email": "s@example.test"})
    from rag_api.auth import staff_session

    staff_session.save({"access_token": SAVED, "refresh_token": "r", "expires_at": 9999999999})
    assert run(["suggest", "--field-id", R1], capsys)[0] == 0
    assert seen == [TOKEN] and api.calls[0][1]["headers"] == {"Authorization": f"Bearer {TOKEN}"}


def test_not_signed_in_says_how_to_sign_in(env, capsys, monkeypatch):
    db = Db()
    env(db)
    monkeypatch.delenv("RAG_STAFF_JWT")
    code, _, err = run(["show", "--template-id", T_OLD], capsys)
    assert code == 2 and "login" in err and "RAG_STAFF_JWT" in err and db.calls == []


@pytest.mark.parametrize("status, code, needle", [(401, 2, "sign in again"), (503, 4, "unavailable")])
def test_a_saved_sign_in_that_cannot_be_renewed_stops_before_any_database_call(env, capsys, monkeypatch, status, code, needle):
    db = Db()
    env(db)
    saved_session(monkeypatch, expires_in=10, refresh_status=status)
    got, out, err = run(["show", "--template-id", T_OLD], capsys)
    assert got == code and needle in err and db.calls == []

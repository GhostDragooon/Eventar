import hashlib
import io
import json
import subprocess
import sys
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
    assert db.call("GET document_versions")[2] == {"document_id": f"eq.{DOC}", "declared_version": "eq.2026-a", "select": "id"}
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


def test_show_prints_the_planned_shape_in_order(env, capsys):
    row = {
        "id": T_OLD, "map_status": "draft",
        "document_versions": {"review_status": "approved", "declared_version": "v1", "documents": {"source_filename": "f.pdf"}},
        "form_fields": [
            {"id": R1, "ordinal": 2, "field_key": "b", "label_text": "B", "field_type": "text", "value_source": "attendee_entered",
             "needs_citation": True, "review_status": "pending",
             "form_field_citations": [{"id": "z", "chunk_id": V2, "quote": "q1", "review_status": "pending"},
                                      {"id": "a", "chunk_id": V1, "quote": "q2", "review_status": "approved"}]},
            {"id": R2, "ordinal": 1, "field_key": "a", "label_text": "A", "field_type": "date", "value_source": "event.title",
             "needs_citation": False, "review_status": "approved", "form_field_citations": []},
        ],
    }
    db = Db(**{"GET form_templates": (200, [row])})
    env(db)
    code, out, _ = run(["show", "--template-id", T_OLD], capsys)
    assert code == 0
    data = json.loads(out)
    assert list(data) == ["template_id", "map_status", "document_review_status", "source_filename", "declared_version", "fields"]
    assert (data["template_id"], data["document_review_status"], data["source_filename"], data["declared_version"]) == (T_OLD, "approved", "f.pdf", "v1")
    assert [f["field_key"] for f in data["fields"]] == ["a", "b"]
    assert list(data["fields"][0]) == ["id", "ordinal", "field_key", "label_text", "field_type", "value_source",
                                       "needs_citation", "review_status", "citations"]
    assert [c["id"] for c in data["fields"][1]["citations"]] == ["a", "z"]
    assert list(data["fields"][1]["citations"][0]) == ["id", "chunk_id", "quote", "review_status"]
    assert db.call("GET form_templates")[2]["select"] == (
        "id,map_status,document_versions(review_status,declared_version,documents(source_filename)),"
        "form_fields(id,ordinal,field_key,label_text,field_type,value_source,needs_citation,review_status,"
        "form_field_citations(id,chunk_id,quote,review_status))")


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

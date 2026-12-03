import io
import json
import os
import secrets
import shutil
import subprocess
import uuid

import httpx
import pytest
from reportlab.pdfgen import canvas

from rag_api import settings
from rag_api.privileged.client import privileged_client
from rag_api.worker.forms import main

pytestmark = pytest.mark.integration
if os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "unit-test-placeholder") == "unit-test-placeholder":
    pytest.skip(
        "SUPABASE_SERVICE_ROLE_KEY is unset or a unit-test placeholder: needs the local Supabase stack "
        "(export the three variables, see README.md)",
        allow_module_level=True,
    )

REP = {"Prefer": "return=representation"}
PSQL = shutil.which("psql") or "/opt/homebrew/opt/libpq/bin/psql"
DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def quoted(values) -> str:
    """SQL list of uuids; uuid.UUID rejects anything else, so no value can carry SQL."""
    return ",".join(f"'{uuid.UUID(str(v))}'" for v in values) or "'00000000-0000-0000-0000-000000000000'"


def make_pdf(extra: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(300, 400))
    c.drawString(10, 10, extra)  # different text, different bytes, different hash
    c.acroForm.textfield(name="Full Name", tooltip="Full name", x=10, y=300, width=100, height=20, fieldFlags="required")
    c.acroForm.checkbox(name="agree", x=10, y=250, size=12, fieldFlags="")
    c.showPage()
    c.save()
    return buf.getvalue()


def test_forms_commands_end_to_end(tmp_path, capsys, monkeypatch):
    run = uuid.uuid4().hex[:8]
    created = {"staff": [], "bodies": [], "orgs": [], "users": []}
    try:
        with privileged_client() as c:
            def insert(table, row):
                r = c.post(f"/rest/v1/{table}", json=row, headers=REP)
                assert r.status_code == 201, (table, r.status_code, r.text)
                return r.json()[0]["id"]

            org = insert("organisations", {"name": f"b9f2a-{run}", "slug": f"b9f2a-{run}"})
            created["orgs"].append(org)
            body_name = f"B9F2A-{run}"
            body = insert("accrediting_bodies", {"organisation_id": org, "short_name": body_name, "full_name": f"B9F2A {run}",
                                                 "cycle_config": {}, "category_taxonomy": {}})
            created["bodies"].append(body)
            password = secrets.token_urlsafe(18)[:24]
            email = f"b9f2a-{secrets.token_hex(4)}@rls-test.invalid"
            r = c.post("/auth/v1/admin/users", json={"email": email, "password": password, "email_confirm": True})
            assert r.status_code == 200, r.status_code
            created["users"].append(r.json()["id"])
            created["staff"].append(insert("staff", {"email": email, "full_name": "B9F2A staff", "role": "eventar_staff",
                                                     "organisation_id": org, "status": "active"}))
        r = httpx.post(f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password",
                       headers={"apikey": settings.SUPABASE_ANON_KEY}, json={"email": email, "password": password})
        assert r.status_code == 200, r.status_code
        monkeypatch.setenv("RAG_STAFF_JWT", r.json()["access_token"])

        def cli(*argv):
            code = main([str(a) for a in argv])
            out = capsys.readouterr()
            return code, out.out.strip(), out.err

        def draft(name: str) -> tuple:
            pdf = tmp_path / f"{name}.pdf"
            pdf.write_bytes(make_pdf(name))
            out = tmp_path / f"{name}.json"
            assert cli("extract", "--pdf", pdf, "--fill-method", "acroform", "--out", out)[0] == 0
            data = json.loads(out.read_text())
            for f in data["fields"]:
                f["needs_citation"] = False  # citations need Stage 3 chunks
            out.write_text(json.dumps(data))
            return pdf, out

        def show(template_id):
            code, out, err = cli("show", "--template-id", template_id)
            assert code == 0, err
            return json.loads(out)

        def approve_through(template_id):
            assert cli("approve-document", "--template-id", template_id, "--basis", "integration test")[0] == 0
            for f in show(template_id)["fields"]:
                assert cli("review", "--item", "field", "--id", f["id"], "--decision", "approved")[0] == 0
            code, out, err = cli("approve", "--template-id", template_id)
            assert code == 0, err
            assert len(out) == 64 and int(out, 16) >= 0

        pdf1, map1 = draft("first")
        code, tid1, err = cli("register", "--map", map1, "--pdf", pdf1, "--body", body_name, "--declared-version", "v1")
        assert code == 0, err
        uuid.UUID(tid1)
        assert show(tid1)["map_status"] == "draft"
        approve_through(tid1)
        assert show(tid1)["map_status"] == "approved"

        pdf2, map2 = draft("second")
        code, tid2, err = cli("register", "--map", map2, "--pdf", pdf2, "--body", body_name, "--declared-version", "v2",
                              "--supersedes", tid1)
        assert code == 0, err
        line = next(json.loads(x) for x in err.splitlines() if x.startswith("{"))
        assert line["code"] == "superseded_form" and line["approved_template_ids"] == [tid1]
        approve_through(tid2)
        assert show(tid2)["map_status"] == "approved"
        assert show(tid1)["map_status"] == "superseded"

        code, out, err = cli("unlink", "--template-id", tid1, "--reason", "test")
        assert (code, out) == (0, "")
        unlinked = next(json.loads(x) for x in err.splitlines() if x.startswith("{"))
        assert unlinked == {"code": "unlinked", "new_file": "second.pdf", "new_version": "v2", "old_file": "first.pdf", "old_version": "v1"}
        assert cli("unlink", "--template-id", tid1, "--reason", "test")[0] == 3
        assert show(tid1)["map_status"] == "superseded"

        code, out, err = cli("retire", "--template-id", tid2, "--reason", "test")
        assert (code, out) == (0, "")
        retired = next(json.loads(x) for x in err.splitlines() if x.startswith("{"))
        assert retired == {"code": "retired", "template_id": tid2, "file": "second.pdf", "version": "v2"}
        assert cli("retire", "--template-id", tid2, "--reason", "test")[0] == 3
        assert show(tid2)["map_status"] == "superseded"
    finally:
        teardown(created)


def teardown(created):
    """Each step runs even when an earlier one failed; a failure is reported at the end, after everything was tried."""
    errors, ids = [], {"docs": [], "versions": [], "templates": []}

    def step(label, fn):
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - collected and re-raised below
            errors.append(f"{label}: {exc!r}")

    def listing(c, table, column, values, select="id"):
        if not values:
            return []
        r = c.get(f"/rest/v1/{table}", params={column: f"in.({','.join(values)})", "select": select})
        assert r.status_code == 200, (table, r.status_code)
        return [x[select] for x in r.json()]

    def delete_staff():
        with privileged_client() as c:
            for i in created["staff"]:
                r = c.delete("/rest/v1/staff", params={"id": f"eq.{i}"})
                assert r.status_code in (200, 204), r.status_code

    def collect():
        with privileged_client() as c:
            ids["docs"] = listing(c, "documents", "body_id", created["bodies"])
            ids["versions"] = listing(c, "document_versions", "document_id", ids["docs"])
            ids["templates"] = listing(c, "form_templates", "document_version_id", ids["versions"])

    def psql():
        # The API role cannot delete approval and form rows, and the rows below depend on them: local psql, teardown only.
        T, V, D = quoted(ids["templates"]), quoted(ids["versions"]), quoted(ids["docs"])
        sql = f"""
        delete from public.form_field_citations where field_id in (select id from public.form_fields where template_id in ({T}));
        delete from public.form_fields where template_id in ({T});
        delete from public.form_templates where id in ({T});
        delete from public.document_relationships where source_document_version_id in ({V}) or target_document_version_id in ({V});
        delete from public.document_approvals where document_version_id in ({V});
        delete from public.document_versions where id in ({V});
        delete from public.documents where id in ({D});
        delete from public.accrediting_bodies where id in ({quoted(created["bodies"])});
        delete from public.organisations where id in ({quoted(created["orgs"])});
        """
        result = subprocess.run([PSQL, DB_URL, "-v", "ON_ERROR_STOP=1", "-q", "-c", sql], capture_output=True, text=True)
        assert result.returncode == 0, result.stderr

    def delete_users():
        with privileged_client() as c:
            for u in created["users"]:
                r = c.delete(f"/auth/v1/admin/users/{u}")
                assert r.status_code in (200, 204), r.status_code

    def nothing_remains():
        with privileged_client() as c:
            left = {
                "staff": listing(c, "staff", "id", created["staff"]),
                "organisations": listing(c, "organisations", "id", created["orgs"]),
                "accrediting_bodies": listing(c, "accrediting_bodies", "id", created["bodies"]),
                "documents": listing(c, "documents", "id", ids["docs"]),
                "document_versions": listing(c, "document_versions", "id", ids["versions"]),
                "form_templates": listing(c, "form_templates", "id", ids["templates"]),
                "form_fields": listing(c, "form_fields", "template_id", ids["templates"]),
                "document_approvals": listing(c, "document_approvals", "document_version_id", ids["versions"]),
                "document_relationships": listing(c, "document_relationships", "source_document_version_id", ids["versions"]),
            }
            for u in created["users"]:
                assert c.get(f"/auth/v1/admin/users/{u}").status_code == 404, "auth user still exists"
        assert not any(left.values()), left

    step("staff row", delete_staff)
    step("collect ids", collect)
    step("psql cleanup", psql)
    step("auth user", delete_users)
    step("nothing remains", nothing_remains)
    assert not errors, errors

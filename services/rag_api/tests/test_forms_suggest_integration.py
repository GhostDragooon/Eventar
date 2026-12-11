"""B9-F4-A on the local stack: suggest -> cite --retrieval-query-id, through the real app. Fixture prefix B9S3D (the shared retrieve fixture; its teardown removes the traces).

The CLI's HTTP call goes to the FastAPI TestClient; the database is the real local stack."""

import json
import os
import types
import uuid

import httpx
import pytest
from test_forms_integration import make_pdf
from test_ingest_integration import psql, quoted
from test_retrieve_integration import ctx, global_doc, lexical_only  # noqa: F401 - fixtures

from rag_api.worker import forms

pytestmark = pytest.mark.integration
if os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "unit-test-placeholder") == "unit-test-placeholder":
    pytest.skip("needs the local Supabase stack (export the three variables, see README.md)", allow_module_level=True)


def test_suggest_then_cite_stores_the_trace_id(ctx, global_doc, tmp_path, capsys, monkeypatch):  # noqa: F811
    token = ctx["auth"]["A"]["Authorization"].removeprefix("Bearer ")
    monkeypatch.setenv("RAG_STAFF_JWT", token)
    post = lambda url, **kw: ctx["client"].post(url.removeprefix("http://127.0.0.1:8100"), json=kw["json"], headers=kw["headers"])  # noqa: E731
    monkeypatch.setattr(forms, "httpx", types.SimpleNamespace(post=post, HTTPError=httpx.HTTPError))  # only the CLI sees the TestClient

    def cli(*argv):
        code = forms.main([str(a) for a in argv])
        out = capsys.readouterr()
        return code, out.out, out.err

    templates = []
    try:
        pdf, out_map = tmp_path / "f.pdf", tmp_path / "f.json"
        pdf.write_bytes(make_pdf("b9f4a " + uuid.uuid4().hex))
        assert cli("extract", "--pdf", pdf, "--fill-method", "acroform", "--out", out_map)[0] == 0
        code, tid, err = cli("register", "--map", out_map, "--pdf", pdf, "--body", ctx["bodies"]["A"], "--declared-version", "f1")
        assert code == 0, err
        templates.append(tid.strip())
        code, shown, err = cli("show", "--template-id", tid.strip())
        field, other = (f["id"] for f in json.loads(shown)["fields"][:2])

        code, out, err = cli("suggest", "--field-id", field, "--query", "wombatquill")
        assert code == 0, err
        lines = out.splitlines()
        query_id = lines[0]
        assert lines[1].startswith("1. ") and "search results, not answers" in err
        chunk_id = lines[1].removeprefix("1. ")
        quote = next(ln for ln in lines if ln.startswith("   quote: ")).removeprefix("   quote: '").removesuffix("'")
        assert "wombatquill" in quote
        assert psql(f"select gate_status from public.retrieval_traces where query_id = '{uuid.UUID(query_id)}'") == "pass"

        code, citation, err = cli("cite", "--field-id", field, "--chunk-id", chunk_id, "--quote", quote, "--retrieval-query-id", query_id)
        assert code == 0, err
        row = psql(f"select retrieval_query_id || '|' || chunk_id || '|' || proposed_by_kind "
                   f"from public.form_field_citations where id = '{uuid.UUID(citation.strip())}'")
        assert row == f"{query_id}|{chunk_id}|staff"

        # without the flag the column stays empty
        code, plain, err = cli("cite", "--field-id", other, "--chunk-id", chunk_id, "--quote", quote)
        assert code == 0, err
        assert psql(f"select coalesce(retrieval_query_id::text, 'none') from public.form_field_citations "
                    f"where id = '{uuid.UUID(plain.strip())}'") == "none"
    finally:
        if templates:  # before the shared teardown: citations point at traces, fields at templates, templates at versions
            T = quoted(templates)
            psql(f"""
            delete from public.form_field_citations where field_id in (select id from public.form_fields where template_id in ({T}));
            delete from public.form_fields where template_id in ({T});
            delete from public.form_templates where id in ({T});""")

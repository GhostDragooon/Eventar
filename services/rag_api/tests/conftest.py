import os

for _name in ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY"):
    os.environ.setdefault(_name, "http://127.0.0.1:54321" if _name == "SUPABASE_URL" else "unit-test-placeholder")

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

# Local stack only (Ivan, 2026-12-11). Checked at import, before any test module loads the app or opens a client:
# with a real key, the URL must be the local stack and RAG_ENV local. settings.py alone accepts any https host
# when RAG_ENV=production, and the test hooks write (assignments, fixtures, audit events).
if os.environ["SUPABASE_SERVICE_ROLE_KEY"] != "unit-test-placeholder" and (
        os.environ["SUPABASE_URL"].rstrip("/") != "http://127.0.0.1:54321" or os.environ.get("RAG_ENV", "local") != "local"):
    # pytest reports an exit raised at conftest import as a usage error (code 4): still fail-closed, no test runs.
    pytest.exit(f"rag_api tests run only against the local stack: SUPABASE_URL is {os.environ['SUPABASE_URL']!r} "
                f"and RAG_ENV is {os.environ.get('RAG_ENV')!r}; need http://127.0.0.1:54321 and RAG_ENV unset or local")


@pytest.fixture(scope="session")
def es256_key():
    return ec.generate_private_key(ec.SECP256R1())


def mock_client(handler) -> httpx.Client:
    return httpx.Client(base_url="http://127.0.0.1:54321", transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def _no_real_staff_session(tmp_path, monkeypatch):
    """A test must never read or write the developer's own saved sign-in."""
    monkeypatch.setenv("EVENTAR_STAFF_SESSION_FILE", str(tmp_path / "staff-session.json"))


@pytest.fixture(scope="session", autouse=True)
def _no_undeclared_global_assignment():
    """Suite start check (Ivan, 2026-12-11), on the local stack only. Fails the run if a global_authority assignment
    is open and not declared in RAG_TEST_DECLARED_ASSIGNMENTS (comma-separated index ids), or if an earlier run was
    killed after pausing one and never restored it. The integration modules pause declared ones and restore them."""
    if os.environ["SUPABASE_SERVICE_ROLE_KEY"] == "unit-test-placeholder":
        yield
        return
    from helpers_stage4 import open_global, orphaned_pauses
    declared = set(filter(None, os.environ.get("RAG_TEST_DECLARED_ASSIGNMENTS", "").split(",")))
    try:
        opened, orphans = open_global(), orphaned_pauses()
    except httpx.HTTPError as error:
        pytest.exit(f"local stack unreachable ({type(error).__name__}): start it, or unset SUPABASE_SERVICE_ROLE_KEY "
                    "for a unit run", returncode=1)
    if undeclared := {f: i for f, i in opened.items() if i not in declared}:
        pytest.exit("open global assignment not declared: " + ", ".join(f"{f}={i}" for f, i in undeclared.items())
                    + ". Declaring it (RAG_TEST_DECLARED_ASSIGNMENTS=<index id>,...) lets this run close it for each "
                    "integration module and reassign it after: another session using it gets lexical-only answers "
                    "meanwhile, so wait for that session instead.", returncode=1)
    if orphans:
        cmd = "PYTHONPATH=src uv run python -m rag_api.worker.indexes assign --index {i} --family {f}"
        pytest.exit("a test run that was killed, or is still running, closed these global assignments and has not "
                    "reassigned them: retrieval is lexical only for them. Once no run is going, restore each (needs "
                    "a staff sign-in; the new row has no approver): "
                    + "; ".join(cmd.format(i=i, f=f) for f, i in orphans.items())
                    + ". To keep lexical only, run the same assign then `indexes close --family <family>`.", returncode=1)
    yield

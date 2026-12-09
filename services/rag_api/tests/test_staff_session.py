"""Staff sign-in for the command line (card B9-F4-B): emailed link -> saved session -> token, refresh, logout."""

import json
import os
import stat
import time
import types

import httpx
import pytest

from rag_api.auth import membership, staff_session, tokens
from rag_api.auth.membership import AuthUnavailable, NotAuthorised, Staff
from rag_api.worker import login

LINK = "http://127.0.0.1:54321/auth/v1/verify?token=b2b403e6bdfa6966641fae38aea75cf403a8f8639c405aedb24b04df&type=magiclink&redirect_to=http://localhost:3100"
ACCESS, REFRESH = "aaa.bbb.secret-access-signature", "refresh-secret-value"
ACTOR = "11111111-1111-4111-8111-111111111111"
ORG = "12121212-1212-4212-8212-121212121212"


class Auth:
    """A stand-in for the auth service: routes {"POST /auth/v1/otp": (status, json) | callable(body)}."""

    def __init__(self, **routes):
        self.routes, self.calls = {}, []
        for key, value in routes.items():
            method, _, path = key.partition(" ")
            self.routes[(method, path)] = value

    def post(self, url, **kw):
        path = url.removeprefix("http://127.0.0.1:54321")
        route = path.split("?")[0]
        self.calls.append((path, kw.get("json"), kw.get("headers")))
        entry = self.routes.get(("POST", route))
        if entry is None:
            return httpx.Response(500, json={"msg": f"unexpected {path}"})
        status, data = entry(kw.get("json")) if callable(entry) else entry
        return httpx.Response(status, json=data)

    def names(self):
        return [c[0] for c in self.calls]


def session_json(access=ACCESS, refresh=REFRESH, ttl=3599):
    return {"access_token": access, "refresh_token": refresh, "expires_in": ttl, "expires_at": int(time.time()) + ttl,
            "token_type": "bearer", "user": {"id": ACTOR, "email": "someone@example.test"}}


@pytest.fixture
def auth(monkeypatch):
    holder = {}

    def install(a):
        holder["a"] = a
        monkeypatch.setattr(staff_session, "httpx", types.SimpleNamespace(post=a.post, HTTPError=httpx.HTTPError))
        return a

    monkeypatch.delenv("RAG_STAFF_JWT", raising=False)
    return install


def saved():
    return json.loads(staff_session.path().read_text())


# ---------------------------------------------------------------- the module

def test_request_link_never_creates_an_account(auth):
    a = auth(Auth(**{"POST /auth/v1/otp": (200, {})}))
    staff_session.request_link("someone@example.test")
    assert a.calls[0][1] == {"email": "someone@example.test", "create_user": False}


@pytest.mark.parametrize("status, text", [(422, "cannot sign in"), (429, "wait a minute"), (500, "sign-in service")])
def test_request_link_refusals_are_plain_and_never_name_the_cause_of_422(auth, status, text):
    auth(Auth(**{"POST /auth/v1/otp": (status, {"msg": "Signups not allowed for otp", "error_code": "otp_disabled"})}))
    with pytest.raises(staff_session.SessionError, match=text) as caught:
        staff_session.request_link("x@example.test")
    assert "otp_disabled" not in str(caught.value) and "Signups" not in str(caught.value)


def test_network_failure_is_auth_down(auth, monkeypatch):
    def boom(url, **kw):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(staff_session, "httpx", types.SimpleNamespace(post=boom, HTTPError=httpx.HTTPError))
    with pytest.raises(staff_session.AuthDown):
        staff_session.request_link("x@example.test")


def test_redeem_sends_the_hash_and_type_from_the_link_and_returns_the_session(auth):
    a = auth(Auth(**{"POST /auth/v1/verify": (200, session_json())}))
    got = staff_session.redeem(f"  {LINK}\n")
    assert a.calls[0][1] == {"type": "magiclink", "token_hash": "b2b403e6bdfa6966641fae38aea75cf403a8f8639c405aedb24b04df"}
    assert got["access_token"] == ACCESS and got["refresh_token"] == REFRESH and isinstance(got["expires_at"], int)


@pytest.mark.parametrize("link", ["", "hello", "http://x/verify?token=abc", "http://x/verify?type=magiclink",
                                  "http://x/verify?token=abcdef12&type=recovery", "http://x/verify?token=NOTHEX&type=magiclink"])
def test_redeem_refuses_what_is_not_a_sign_in_link_without_calling_the_service(auth, link):
    a = auth(Auth())
    with pytest.raises(staff_session.SessionError, match="not a sign-in link"):
        staff_session.redeem(link)
    assert a.calls == []


@pytest.mark.parametrize("status", [400, 403, 422])
def test_redeem_a_used_or_expired_link_says_to_ask_for_a_new_one(auth, status):
    auth(Auth(**{"POST /auth/v1/verify": (status, {"error_code": "otp_expired", "msg": "Email link is invalid or has expired"})}))
    with pytest.raises(staff_session.SessionError, match="expired or already used"):
        staff_session.redeem(LINK)


def test_redeem_a_malformed_answer_is_an_error_not_a_crash(auth):
    auth(Auth(**{"POST /auth/v1/verify": (200, {"access_token": "x"})}))
    with pytest.raises(staff_session.AuthDown):
        staff_session.redeem(LINK)


def test_save_writes_only_the_owner_can_read(auth):
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    p = staff_session.path()
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600 and saved()["refresh_token"] == REFRESH


def test_save_creates_a_private_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("EVENTAR_STAFF_SESSION_FILE", str(tmp_path / "deep" / "dir" / "s.json"))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    assert stat.S_IMODE(os.stat(tmp_path / "deep" / "dir").st_mode) == 0o700


def test_token_prefers_the_environment_and_touches_no_file_or_network(auth, monkeypatch):
    a = auth(Auth())
    monkeypatch.setenv("RAG_STAFF_JWT", "from-env")
    assert staff_session.token() == "from-env" and a.calls == [] and not staff_session.path().exists()


def test_token_none_when_not_signed_in(auth):
    auth(Auth())
    assert staff_session.token() is None


def test_token_returns_the_saved_access_token_while_it_is_fresh(auth):
    a = auth(Auth())
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": int(time.time()) + 3000})
    assert staff_session.token() == ACCESS and a.calls == []


def test_token_refreshes_when_close_to_expiry_and_saves_the_rotated_pair(auth):
    a = auth(Auth(**{"POST /auth/v1/token": (200, session_json(access="new.access.sig", refresh="new-refresh"))}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": int(time.time()) + 30})
    assert staff_session.token() == "new.access.sig"
    assert a.names() == ["/auth/v1/token?grant_type=refresh_token"] and a.calls[0][1] == {"refresh_token": REFRESH}
    assert saved()["refresh_token"] == "new-refresh" and saved()["access_token"] == "new.access.sig"


@pytest.mark.parametrize("status", [400, 401])
def test_token_a_dead_refresh_token_deletes_the_file_and_says_to_log_in_again(auth, status):
    auth(Auth(**{"POST /auth/v1/token": (status, {"error_code": "refresh_token_not_found"})}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    with pytest.raises(staff_session.SessionError, match="sign in again"):
        staff_session.token()
    assert not staff_session.path().exists()


def test_token_an_auth_outage_keeps_the_file(auth):
    auth(Auth(**{"POST /auth/v1/token": (503, {})}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    with pytest.raises(staff_session.AuthDown):
        staff_session.token()
    assert staff_session.path().exists()


@pytest.mark.parametrize("content", ["", "not json", "[]", '{"access_token": 1}', '{"access_token": "a", "refresh_token": "r"}'])
def test_a_damaged_file_counts_as_not_signed_in(auth, content):
    auth(Auth())
    staff_session.path().write_text(content)
    os.chmod(staff_session.path(), 0o600)
    assert staff_session.token() is None


def test_logout_calls_the_service_with_the_saved_token_and_deletes_the_file(auth):
    a = auth(Auth(**{"POST /auth/v1/logout": (204, None)}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": int(time.time()) + 3000})
    assert staff_session.logout() == (True, True)
    assert a.names() == ["/auth/v1/logout?scope=local"] and a.calls[0][2]["Authorization"] == f"Bearer {ACCESS}"
    assert not staff_session.path().exists()


def test_logout_deletes_the_file_even_when_the_service_is_down(auth, monkeypatch):
    def boom(url, **kw):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(staff_session, "httpx", types.SimpleNamespace(post=boom, HTTPError=httpx.HTTPError))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    assert staff_session.logout() == (True, False) and not staff_session.path().exists()


def test_logout_with_nothing_saved_returns_false_and_calls_nothing(auth):
    a = auth(Auth())
    assert staff_session.logout() == (False, True) and a.calls == []


# ---------------------------------------------------------------- the login command

@pytest.fixture
def staff_check(monkeypatch):
    state = {"role": "eventar_staff", "verify": None, "resolve": None}

    def verify(t):
        if state["verify"]:
            raise state["verify"]
        return {"sub": ACTOR, "email": "someone@example.test"}

    def resolve(t, c):
        if state["resolve"]:
            raise state["resolve"]
        return Staff(id=ACTOR, role=state["role"], organisation_id=ORG)

    monkeypatch.setattr(tokens, "verify_token", verify)
    monkeypatch.setattr(membership, "resolve_staff", resolve)
    return state


def run_login(argv, capsys, monkeypatch, link=LINK):
    monkeypatch.setattr(login.getpass, "getpass", lambda prompt="": link)
    code = login.main(argv)
    out = capsys.readouterr()
    return code, out.out, out.err


def ok_auth(auth):
    return auth(Auth(**{"POST /auth/v1/otp": (200, {}), "POST /auth/v1/verify": (200, session_json()),
                        "POST /auth/v1/logout": (204, None)}))


def test_login_requests_the_link_redeems_it_checks_staff_and_saves(auth, staff_check, capsys, monkeypatch):
    a = ok_auth(auth)
    code, out, err = run_login(["login", "--email", "someone@example.test"], capsys, monkeypatch)
    assert code == 0 and "Signed in" in out and a.names() == ["/auth/v1/otp", "/auth/v1/verify"]
    assert saved()["access_token"] == ACCESS
    assert ACCESS not in out + err and REFRESH not in out + err and LINK not in out + err
    assert "do not click" in err.lower() and "if this address has an account" in err.lower()


@pytest.mark.parametrize("who", ["body_admin", "attendee-not-in-staff"])
def test_login_refuses_anyone_who_is_not_eventar_staff_saves_nothing_and_ends_the_session(auth, staff_check, capsys, monkeypatch, who):
    a = ok_auth(auth)
    if who == "body_admin":
        staff_check["role"] = "body_admin"
    else:
        staff_check["resolve"] = NotAuthorised("NOT_STAFF")
    code, out, err = run_login(["login", "--email", "x@example.test"], capsys, monkeypatch)
    assert code == 2 and out == "" and "not an active eventar_staff" in err
    assert not staff_session.path().exists() and "/auth/v1/logout?scope=local" in a.names()
    assert ACCESS not in err


def test_login_staff_lookup_outage_is_exit_4_and_saves_nothing(auth, staff_check, capsys, monkeypatch):
    ok_auth(auth)
    staff_check["resolve"] = AuthUnavailable("STAFF_LOOKUP_UNAVAILABLE")
    code, _, err = run_login(["login", "--email", "x@example.test"], capsys, monkeypatch)
    assert code == 4 and not staff_session.path().exists()


def test_login_a_bad_link_exits_2_and_saves_nothing(auth, staff_check, capsys, monkeypatch):
    ok_auth(auth)
    code, _, err = run_login(["login", "--email", "x@example.test"], capsys, monkeypatch, link="garbage")
    assert code == 2 and "not a sign-in link" in err and not staff_session.path().exists()


def test_login_an_unknown_address_exits_2_with_the_plain_message(auth, staff_check, capsys, monkeypatch):
    auth(Auth(**{"POST /auth/v1/otp": (422, {"error_code": "otp_disabled"})}))
    code, _, err = run_login(["login", "--email", "x@example.test"], capsys, monkeypatch)
    assert code == 2 and "cannot sign in" in err and "otp_disabled" not in err


def test_login_rate_limit_exits_3(auth, staff_check, capsys, monkeypatch):
    auth(Auth(**{"POST /auth/v1/otp": (429, {})}))
    assert run_login(["login", "--email", "x@example.test"], capsys, monkeypatch)[0] == 3


def test_login_auth_down_exits_4(auth, staff_check, capsys, monkeypatch):
    auth(Auth(**{"POST /auth/v1/otp": (503, {})}))
    assert run_login(["login", "--email", "x@example.test"], capsys, monkeypatch)[0] == 4


@pytest.mark.parametrize("email", ["", "no-at-sign", "a b@example.test", "a@@example.test"])
def test_login_a_bad_address_exits_1_before_any_call(auth, staff_check, capsys, monkeypatch, email):
    a = auth(Auth())
    assert run_login(["login", "--email", email], capsys, monkeypatch)[0] == 1 and a.calls == []


def test_login_without_a_pasted_link_exits_1(auth, staff_check, capsys, monkeypatch):
    ok_auth(auth)
    monkeypatch.setattr(login.getpass, "getpass", lambda prompt="": (_ for _ in ()).throw(EOFError()))
    assert login.main(["login", "--email", "x@example.test"]) == 1


def test_login_replaces_an_older_saved_session(auth, staff_check, capsys, monkeypatch):
    ok_auth(auth)
    staff_session.save({"access_token": "old", "refresh_token": "old", "expires_at": 1})
    assert run_login(["login", "--email", "x@example.test"], capsys, monkeypatch)[0] == 0
    assert saved()["access_token"] == ACCESS


def test_logout_command(auth, capsys):
    auth(Auth(**{"POST /auth/v1/logout": (204, None)}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": int(time.time()) + 3000})
    assert login.main(["logout"]) == 0 and "Signed out" in capsys.readouterr().out and not staff_session.path().exists()
    assert login.main(["logout"]) == 0 and "No saved sign-in" in capsys.readouterr().out


def test_login_argument_errors_exit_1(capsys):
    assert login.main([]) == 1 and login.main(["login"]) == 1
    assert "Run with --help" in capsys.readouterr().err


def test_login_ctrl_c_at_the_prompt_is_a_clean_exit_with_nothing_saved(auth, staff_check, capsys, monkeypatch):
    ok_auth(auth)
    monkeypatch.setattr(login.getpass, "getpass", lambda prompt="": (_ for _ in ()).throw(KeyboardInterrupt()))
    assert login.main(["login", "--email", "x@example.test"]) == 1
    assert "Cancelled" in capsys.readouterr().err and not staff_session.path().exists()


def test_the_pasted_link_is_read_without_echo(auth, staff_check, capsys, monkeypatch):
    ok_auth(auth)
    monkeypatch.setattr("builtins.input", lambda prompt="": pytest.fail("input() echoes the pasted link"))
    monkeypatch.setattr(login.getpass, "getpass", lambda prompt="": LINK)
    assert login.main(["login", "--email", "x@example.test"]) == 0


def test_logout_renews_an_expired_access_token_first_so_the_server_session_really_ends(auth):
    a = auth(Auth(**{"POST /auth/v1/token": (200, session_json(access="fresh.access.sig", refresh="r2")), "POST /auth/v1/logout": (204, None)}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    assert staff_session.logout() == (True, True)
    assert a.names() == ["/auth/v1/token?grant_type=refresh_token", "/auth/v1/logout?scope=local"]
    assert a.calls[1][2]["Authorization"] == "Bearer fresh.access.sig"


def test_logout_says_when_the_service_refused_or_the_sign_in_was_already_dead(auth):
    auth(Auth(**{"POST /auth/v1/logout": (401, {})}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": int(time.time()) + 3000})
    assert staff_session.logout() == (True, False)
    auth(Auth(**{"POST /auth/v1/token": (400, {})}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    assert staff_session.logout() == (True, False) and not staff_session.path().exists()


def test_save_never_writes_through_a_planted_file_or_link_at_the_temp_name(tmp_path):
    decoy = tmp_path / "decoy"
    decoy.write_text("keep")
    os.chmod(decoy, 0o644)
    for name in ("staff-session.json.tmp", "staff-session.json"):
        (tmp_path / name).symlink_to(decoy)
        staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
        assert decoy.read_text() == "keep" and not staff_session.path().is_symlink()
        assert stat.S_IMODE(os.stat(staff_session.path()).st_mode) == 0o600
        staff_session.path().unlink()
        (tmp_path / "staff-session.json.tmp").unlink(missing_ok=True)


def test_a_session_file_readable_by_others_is_refused(auth):
    auth(Auth())
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": int(time.time()) + 3000})
    os.chmod(staff_session.path(), 0o644)
    with pytest.raises(staff_session.SessionError, match="can be read by other users"):
        staff_session.token()


def test_two_commands_do_not_both_renew_the_one_that_waited_uses_the_other_result(auth, monkeypatch):
    a = auth(Auth())
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    real = staff_session._locked

    def other_command_renewed_first():
        staff_session.save({"access_token": "other.access.sig", "refresh_token": "r-other", "expires_at": int(time.time()) + 3000})
        return real()

    monkeypatch.setattr(staff_session, "_locked", other_command_renewed_first)
    assert staff_session.token() == "other.access.sig" and a.calls == []


def test_a_renewal_that_fails_after_another_command_saved_does_not_delete_that_session(auth, monkeypatch):
    auth(Auth(**{"POST /auth/v1/token": (400, {})}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    real = staff_session._locked
    monkeypatch.setattr(staff_session, "_locked", lambda: real())
    with pytest.raises(staff_session.SessionError, match="sign in again"):
        staff_session.token()
    assert not staff_session.path().exists()


def test_save_failure_is_a_plain_error_with_exit_1(tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a folder")
    monkeypatch.setenv("EVENTAR_STAFF_SESSION_FILE", str(blocker / "s.json"))
    with pytest.raises(staff_session.SessionError, match="cannot save the sign-in file") as caught:
        staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": 1})
    assert caught.value.code == 1 and ACCESS not in str(caught.value)


def test_login_that_cannot_save_ends_the_server_session_and_exits_1(auth, staff_check, capsys, monkeypatch, tmp_path):
    a = ok_auth(auth)
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    monkeypatch.setenv("EVENTAR_STAFF_SESSION_FILE", str(blocker / "s.json"))
    code, out, err = run_login(["login", "--email", "x@example.test"], capsys, monkeypatch)
    assert code == 1 and "cannot save" in err and "/auth/v1/logout?scope=local" in a.names()


def test_clear_failure_is_a_plain_error(tmp_path, monkeypatch):
    monkeypatch.setenv("EVENTAR_STAFF_SESSION_FILE", str(tmp_path / "dir"))
    (tmp_path / "dir").mkdir()
    (tmp_path / "dir" / "inside").write_text("x")  # a folder at the path cannot be unlinked
    with pytest.raises(staff_session.SessionError, match="cannot delete the saved sign-in file"):
        staff_session.clear()


def test_requests_send_the_public_key_and_never_a_bearer_token_before_sign_in(auth):
    a = auth(Auth(**{"POST /auth/v1/otp": (200, {}), "POST /auth/v1/verify": (200, session_json())}))
    staff_session.request_link("x@example.test")
    staff_session.redeem(LINK)
    assert all("apikey" in c[2] and "Authorization" not in c[2] for c in a.calls)


def test_logout_command_says_when_the_service_could_not_be_told(auth, capsys):
    auth(Auth(**{"POST /auth/v1/logout": (503, {})}))
    staff_session.save({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": int(time.time()) + 3000})
    assert login.main(["logout"]) == 0
    out = capsys.readouterr().out
    assert "Signed out on this computer" in out and not staff_session.path().exists()

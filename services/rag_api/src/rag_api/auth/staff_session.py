"""Staff sign-in kept on disk for the command line tools (card B9-F4-B).

An emailed link becomes a saved session (access and refresh token) in a file only its owner can read. `token()` returns a
fresh access token, renewing it when it is close to expiry. `RAG_STAFF_JWT` still wins, so unattended runs keep working.
Messages never contain a token, a link or an address the service did not already show the user.
"""

import contextlib
import fcntl
import json
import os
import re
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx

from rag_api import settings

MARGIN_SECONDS = 60
LINK_TYPE = "magiclink"
HEADERS = {"apikey": settings.SUPABASE_ANON_KEY}


class SessionError(Exception):
    """A message safe to print. `code` is the command-line exit code."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


class AuthDown(SessionError):
    def __init__(self, message: str = "the sign-in service is unavailable: ask a developer to check the local stack (supabase status)"):
        super().__init__(message, 4)


def path() -> Path:
    return Path(os.environ.get("EVENTAR_STAFF_SESSION_FILE") or Path.home() / ".config" / "eventar" / "staff-session.json")


def save(session: dict) -> None:
    """mkstemp creates the file new (O_EXCL, mode 0600), so a planted file or link at the temp name is never written through."""
    target = path()
    try:
        target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd, temp = tempfile.mkstemp(dir=target.parent, prefix=target.name + ".")
        try:
            with os.fdopen(fd, "w") as handle:
                json.dump({k: session[k] for k in ("access_token", "refresh_token", "expires_at")}, handle)
            os.replace(temp, target)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(temp)
            raise
    except OSError as error:
        raise SessionError(f"cannot save the sign-in file {target}: {error.strerror or 'permission denied'}", 1) from None


def load() -> dict | None:
    try:
        if os.stat(path()).st_mode & 0o077:
            raise SessionError(f"the saved sign-in file {path()} can be read by other users: delete it, then run login again")
        data = json.loads(path().read_text())
    except (OSError, ValueError):
        return None
    ok = (isinstance(data, dict) and isinstance(data.get("access_token"), str) and isinstance(data.get("refresh_token"), str)
          and isinstance(data.get("expires_at"), int))
    return data if ok else None


def clear() -> bool:
    try:
        path().unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError as error:
        raise SessionError(f"cannot delete the saved sign-in file {path()}: {error.strerror}. Delete it by hand.", 1) from None


@contextlib.contextmanager
def _locked():
    """One command renews at a time: a refresh token works once, so two renewals would end the session.
    ponytail: fcntl is Unix only (macOS, Linux), which is where staff run these tools."""
    lock = path().with_name(path().name + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(os.open(lock, os.O_WRONLY | os.O_CREAT, 0o600), "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _post(route: str, body: dict | None = None, bearer: str | None = None) -> httpx.Response:
    headers = {**HEADERS, **({"Authorization": f"Bearer {bearer}"} if bearer else {})}
    try:
        return httpx.post(f"{settings.SUPABASE_URL}{route}", json=body, headers=headers, timeout=30)
    except httpx.HTTPError:
        raise AuthDown from None


def _session(res: httpx.Response) -> dict:
    try:
        data = res.json()
        expires = data.get("expires_at")
        return {"access_token": data["access_token"], "refresh_token": data["refresh_token"],
                "expires_at": expires if isinstance(expires, int) else int(time.time()) + int(data["expires_in"])}
    except (ValueError, KeyError, TypeError, AttributeError):
        raise AuthDown("the sign-in service sent an unexpected answer") from None


def request_link(email: str) -> None:
    """Ask for a sign-in email. create_user False: an address with no account gets nothing, and no account is made."""
    res = _post("/auth/v1/otp", {"email": email, "create_user": False})
    if res.status_code == 200:
        return
    if res.status_code == 422:
        raise SessionError("that address cannot sign in here: check it, or ask an admin")
    if res.status_code == 429:
        raise SessionError("too many requests: wait a minute and try again", 3)
    raise AuthDown(f"the sign-in service is unavailable (HTTP {res.status_code}): ask a developer to check the local stack (supabase status)")


def redeem(link: str) -> dict:
    """The link from the email carries a one-time hash. Exchanging it is what the web callback does."""
    query = parse_qs(urlsplit(link.strip()).query)
    code, kind = (query.get("token") or [""])[0], (query.get("type") or [""])[0]
    if not re.fullmatch(r"[0-9a-fA-F]{8,}", code) or kind != LINK_TYPE:
        raise SessionError("that is not a sign-in link from the email: copy the address of the link and paste it whole")
    res = _post("/auth/v1/verify", {"type": kind, "token_hash": code})
    if res.status_code in (400, 403, 422):
        raise SessionError("the link is invalid, expired or already used: run login again for a new one")
    if res.status_code != 200:
        raise AuthDown(f"the sign-in service is unavailable (HTTP {res.status_code}): ask a developer to check the local stack (supabase status)")
    return _session(res)


def refresh(refresh_token: str) -> dict:
    res = _post("/auth/v1/token?grant_type=refresh_token", {"refresh_token": refresh_token})
    if res.status_code in (400, 401):
        raise SessionError("the saved sign-in has expired or was ended: sign in again with the login command")
    if res.status_code != 200:
        raise AuthDown(f"the sign-in service is unavailable (HTTP {res.status_code}): ask a developer to check the local stack (supabase status)")
    return _session(res)


def token() -> str | None:
    """The environment first, then the saved session (renewed when it has under a minute left). None: not signed in."""
    env = os.environ.get("RAG_STAFF_JWT")
    if env:
        return env
    saved = load()
    if not saved:
        return None
    if saved["expires_at"] - time.time() > MARGIN_SECONDS:
        return saved["access_token"]
    with _locked():
        current = load()  # another command may have renewed while this one waited for the lock
        if not current:
            return None
        if current["expires_at"] - time.time() > MARGIN_SECONDS:
            return current["access_token"]
        try:
            renewed = refresh(current["refresh_token"])
        except AuthDown:
            raise
        except SessionError:
            clear()
            raise
        save(renewed)
        return renewed["access_token"]


def end_server_session(access_token: str) -> bool:
    """Best effort: True when the service ended the session. An outage must not block signing out."""
    try:
        return _post("/auth/v1/logout?scope=local", None, access_token).status_code in (200, 204)
    except AuthDown:
        return False


def logout() -> tuple[bool, bool]:
    """(a saved sign-in existed, the server session was ended). An expired access token is renewed first: logout needs a live one."""
    saved = load()
    ended = True
    if saved:
        access = saved["access_token"]
        if saved["expires_at"] - time.time() <= MARGIN_SECONDS:
            try:
                access = refresh(saved["refresh_token"])["access_token"]
            except SessionError:
                access = None  # already ended on the server, or the service is down
        ended = bool(access) and end_server_session(access)
        if access is None:
            ended = False
    return clear(), ended

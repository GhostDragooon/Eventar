"""PostgREST calls with the R4.2 error rule: the SQLSTATE comes from the body, never the HTTP status."""

import httpx


class PgError(Exception):
    def __init__(self, code: str | None, retriable: bool):
        super().__init__(code or "no code")
        self.code, self.retriable = code, retriable


def send(client: httpx.Client, method: str, path: str, **kwargs):
    """PostgREST call. Any non-2xx raises PgError with the SQLSTATE from the body (R4.2), never the HTTP status."""
    try:
        res = client.request(method, path, **kwargs)
    except httpx.TransportError:
        raise PgError(None, True) from None
    if res.status_code >= 300:
        try:
            code = res.json().get("code")
        except (ValueError, AttributeError):
            code = None
        code = code if isinstance(code, str) and code else None
        retriable = (code is None and res.status_code >= 500) or (code or "")[:2] in ("08", "53")
        raise PgError(code, retriable)
    return res.json() if res.content else None

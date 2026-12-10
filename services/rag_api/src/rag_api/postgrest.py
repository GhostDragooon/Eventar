"""PostgREST calls with the R4.2 error rule: the SQLSTATE comes from the body, never the HTTP status."""

import httpx


class PgError(Exception):
    def __init__(self, code: str | None, retriable: bool, message: str | None = None):
        super().__init__(code or "no code")
        self.code, self.retriable, self.message = code, retriable, message


def send(client: httpx.Client, method: str, path: str, **kwargs):
    """PostgREST call. Any non-2xx raises PgError with the SQLSTATE from the body (R4.2), never the HTTP status."""
    try:
        res = client.request(method, path, **kwargs)
    except httpx.TransportError:
        raise PgError(None, True) from None
    if res.status_code >= 300:
        try:
            body = res.json()
            code, message = body.get("code"), body.get("message")
        except (ValueError, AttributeError):
            code = message = None
        code = code if isinstance(code, str) and code else None
        message = message if isinstance(message, str) and message else None
        retriable = (code is None and res.status_code >= 500) or (code or "")[:2] in ("08", "53")
        raise PgError(code, retriable, message)
    return res.json() if res.content else None

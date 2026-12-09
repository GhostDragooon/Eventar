"""Shared request plumbing (B9-S3-C, R4.2). Never imports rag_api.privileged."""

import logging
from dataclasses import dataclass
from typing import Annotated

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from rag_api.auth.membership import AuthUnavailable, NotAuthorised, Staff, resolve_staff
from rag_api.auth.tokens import verify_token

log = logging.getLogger("rag_api")
MAX_BODY_BYTES = 25 * 1024 * 1024


class ApiError(Exception):
    def __init__(self, status: int, code: str, headers: dict[str, str] | None = None):
        self.status, self.code, self.headers = status, code, headers


@dataclass(frozen=True)
class Caller:
    token: str
    claims: dict
    staff: Staff


def install_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def _body_limit(request: Request, call_next):
        # FastAPI reads the whole body before auth runs, so refuse a declared oversize body first.
        # ponytail: a chunked upload with no Content-Length is still read in full; cap it at the proxy at deploy.
        length = request.headers.get("content-length", "")
        if length.isdigit() and int(length) > MAX_BODY_BYTES:
            return JSONResponse({"error": "INVALID_FILE"}, status_code=400)
        return await call_next(request)

    @app.exception_handler(ApiError)
    def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse({"error": exc.code}, status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    def _invalid(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return JSONResponse({"error": "INVALID_REQUEST"}, status_code=400)


def _unavailable(exc: AuthUnavailable) -> ApiError:
    log.warning("auth unavailable code=%s", exc)
    return ApiError(503, "AUTH_UNAVAILABLE")


def _authenticate(authorization: str | None) -> Caller:
    scheme, _, token = (authorization or "").partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token or " " in token:
        raise ApiError(401, "AUTH_FAILED", {"WWW-Authenticate": "Bearer"})
    try:
        claims = verify_token(token)
    except AuthUnavailable as exc:
        raise _unavailable(exc) from None
    except NotAuthorised as exc:
        log.info("auth failed code=%s", exc)
        raise ApiError(401, "AUTH_FAILED", {"WWW-Authenticate": "Bearer"}) from None
    try:
        staff = resolve_staff(token, claims)
    except AuthUnavailable as exc:
        raise _unavailable(exc) from None
    except NotAuthorised as exc:
        log.info("not authorised sub=%s code=%s", claims.get("sub"), exc)
        raise ApiError(403, "NOT_AUTHORISED") from None
    log.info("staff=%s", staff.id)
    return Caller(token=token, claims=claims, staff=staff)


def current_staff(authorization: Annotated[str | None, Header()] = None) -> Staff:
    return _authenticate(authorization).staff


def current_caller(authorization: Annotated[str | None, Header()] = None) -> Caller:
    return _authenticate(authorization)

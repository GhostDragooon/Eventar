"""Accreditation application snapshots: generate one from an event, download its form again, and ask whether the event changed since."""

import base64
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from rag_api import postgrest
from rag_api.api import ApiError, Caller, current_caller
from rag_api.routers.documents import api_error
from rag_api.user_scoped.client import user_client

router = APIRouter()
log = logging.getLogger("rag_api")
ROLES = ("organiser_admin", "organiser_member", "eventar_staff")


def organiser(caller: Annotated[Caller, Depends(current_caller)]) -> Caller:
    if caller.staff.role not in ROLES:
        raise ApiError(403, "NOT_AUTHORISED")
    return caller


class Generate(BaseModel):
    body_id: UUID


def guarded(fn, caller: Caller):
    """Runs `fn(client)` as the caller, so row-level security and the RPC's organisation gate decide. A database refusal becomes its API error."""
    from rag_api.forms import snapshot  # lazy: the form stack (docx, pdfplumber, lxml) is not in the default install, so the API must import without it
    try:
        with user_client(caller.token) as c:
            return fn(c)
    except postgrest.PgError as exc:
        raise api_error(exc) from None
    except snapshot.SnapshotChanged as exc:
        log.warning("snapshot refused: %s", exc)
        raise ApiError(409, "SNAPSHOT_CHANGED") from None  # the versioned files moved or the bytes differ; the message is in the log
    except ValueError as exc:  # no rules for this body: the request, not the snapshot, is wrong
        log.warning("snapshot request refused: %s", exc)
        raise ApiError(400, "INVALID_REQUEST") from None


@router.post("/events/{event_id}/application-snapshots")
def create(event_id: UUID, req: Generate, caller: Annotated[Caller, Depends(organiser)]) -> dict:
    from rag_api.forms import snapshot
    out = guarded(lambda c: snapshot.generate(c, str(event_id), str(req.body_id), actor=str(caller.staff.id)), caller)
    if out["snapshot"] is None:
        return {"snapshot_id": None, "review": out["review"], "unverified": out.get("unverified", [])}
    s = out["snapshot"]
    return {"snapshot_id": s["id"], "record_sha256": s["record_sha256"], "output_sha256": s["output_sha256"], "verified": out["verified"], "complete": out["complete"],
            "review": out["review"], "docx_base64": base64.b64encode(out["docx"]).decode()}


@router.get("/application-snapshots/{snapshot_id}/docx")
def docx(snapshot_id: UUID, caller: Annotated[Caller, Depends(organiser)]) -> dict:
    from rag_api.forms import snapshot
    return {"docx_base64": base64.b64encode(guarded(lambda c: snapshot.regenerate(c, str(snapshot_id)), caller)).decode()}


@router.get("/application-snapshots/{snapshot_id}/drift")
def drift(snapshot_id: UUID, caller: Annotated[Caller, Depends(organiser)]) -> dict:
    from rag_api.forms import snapshot
    changed = guarded(lambda c: snapshot.drift(c, str(snapshot_id)), caller)
    return {"changed": changed, "source_changed": bool(changed)}

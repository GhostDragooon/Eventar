import logging
from contextlib import asynccontextmanager
from typing import Annotated
from urllib.parse import urlparse

from fastapi import Depends, FastAPI

from rag_api import __version__, config_pins, settings
from rag_api.api import current_staff, install_handlers
from rag_api.auth.membership import Staff
from rag_api.routers import documents, retrieve, snapshots

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
log = logging.getLogger("rag_api")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    config_pins.verify()
    log.info(
        "start env=%s supabase_host=%s version=%s",
        settings.RAG_ENV, urlparse(settings.SUPABASE_URL).hostname, __version__,
    )
    yield


app = FastAPI(
    title="rag-api", version=__version__, lifespan=_lifespan,
    docs_url=None, redoc_url=None, openapi_url=None,
)
install_handlers(app)
app.include_router(documents.router)
app.include_router(retrieve.router)
app.include_router(snapshots.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/whoami")
def whoami(staff: Annotated[Staff, Depends(current_staff)]) -> dict:
    return {
        "staff_id": str(staff.id),
        "role": staff.role,
        "organisation_id": str(staff.organisation_id),
    }

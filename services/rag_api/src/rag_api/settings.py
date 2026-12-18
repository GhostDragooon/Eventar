"""Environment, read once at import. Never reads .env.local."""

import math
import os
from pathlib import Path
from urllib.parse import urlparse


def _require(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(
            f"{name} is not set. Export it from `supabase status -o env` (see services/rag_api/README.md)"
        )
    return value


RAG_ENV = os.environ.get("RAG_ENV", "local")
SUPABASE_URL = _require("SUPABASE_URL").rstrip("/")
SUPABASE_ANON_KEY = _require("SUPABASE_ANON_KEY")
SUPABASE_SERVICE_ROLE_KEY = _require("SUPABASE_SERVICE_ROLE_KEY")

_url = urlparse(SUPABASE_URL)
if RAG_ENV == "production":
    if _url.scheme != "https":
        raise RuntimeError("SUPABASE_URL must use https when RAG_ENV=production")
elif _url.hostname != "127.0.0.1":
    # The local token issuer is http://127.0.0.1:54321/auth/v1, so "localhost" fails the issuer check.
    raise RuntimeError(
        "SUPABASE_URL host must be 127.0.0.1 (not localhost: the token issuer is "
        "http://127.0.0.1:54321/auth/v1). Set RAG_ENV=production for any other host."
    )

# Gate 2: RAG_RERANKER names a reranker in rerankers.NAMES ("" = none). RAG_RERANK_MIN_SCORE is the gate threshold on the top reranked
# logit; unset = no threshold. Both are read once at import, like every setting here.
RAG_RERANKER = os.environ.get("RAG_RERANKER", "")
RAG_RERANK_MIN_SCORE = float(os.environ["RAG_RERANK_MIN_SCORE"]) if os.environ.get("RAG_RERANK_MIN_SCORE") else None
if RAG_RERANK_MIN_SCORE is not None and not math.isfinite(RAG_RERANK_MIN_SCORE):  # nan compares False with everything: the gate would never abstain
    raise RuntimeError("RAG_RERANK_MIN_SCORE must be a finite number.")
if RAG_RERANKER and RAG_RERANK_MIN_SCORE is None:
    raise RuntimeError("RAG_RERANKER is set but RAG_RERANK_MIN_SCORE is not. A reranker never runs without a confidence minimum.")

# B9-S3-C file store: <RAG_STORE_DIR>/<sha256>.pdf. Read at call time by store.py, so tests can monkeypatch it.
_up = Path(__file__).resolve().parents
REPO_ROOT = _up[4] if len(_up) > 4 else _up[-1]  # the image keeps the code at /app/src/rag_api: there is no repo root, the deploy sets RAG_STORE_DIR
RAG_STORE_DIR = Path(os.environ.get("RAG_STORE_DIR", str(REPO_ROOT / "scratch-demo" / "rag-store")))

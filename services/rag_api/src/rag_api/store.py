"""Local source-file store (B9-S3-C, R4.1 default 3): <settings.RAG_STORE_DIR>/<sha256>.pdf."""

import hashlib
import os
import tempfile

from rag_api import settings


def _path(sha: str):
    if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("sha must be 64 lower-case hex characters")
    return settings.RAG_STORE_DIR / f"{sha}.pdf"


def put(data: bytes) -> str:
    """Writes the bytes once (temp file plus atomic rename) and returns their sha. An existing file must match."""
    sha = hashlib.sha256(data).hexdigest()
    path = _path(sha)
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise RuntimeError("stored file does not match its name")
        return sha
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
    return sha


def get(sha: str) -> bytes:
    """Raises FileNotFoundError when absent."""
    return _path(sha).read_bytes()

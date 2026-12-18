"""Stage 4 vector retriever (R5.2): the index's own rag_vector_search_<8 hex> under the caller's token."""

import httpx

from rag_api.postgrest import send

LIMIT = 100


def search(client: httpx.Client, function_name: str, embedding: list[float], families: list[str]) -> list[dict]:
    """Candidates in the database's order (similarity desc, content hash, ordinal, chunk id; the frozen index only, see migration 20261218060000). function_name comes from the index row, never the request."""
    return send(client, "POST", f"/rest/v1/rpc/{function_name}",
                json={"p_embedding": embedding, "p_families": families, "p_limit": LIMIT}) or []

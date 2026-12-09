"""Stage 3 lexical retriever (R2.6): rag_lexical_search under the caller's own token, so RLS decides visibility."""

import httpx

from rag_api.postgrest import send

LIMIT = 100


def search(client: httpx.Client, query: str, families: list[str]) -> list[dict]:
    """Candidates in the database's order (rank desc, chunk id), each with its eligibility columns."""
    return send(client, "POST", "/rest/v1/rpc/rag_lexical_search",
                json={"p_query": query, "p_families": families, "p_limit": LIMIT}) or []

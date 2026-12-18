"""Stage 3 lexical retriever (R2.6): rag_lexical_search under the caller's own token, so RLS decides visibility."""

import re

import httpx

from rag_api.postgrest import send

LIMIT = 100


def or_query(query: str) -> str:
    """Any word may match (Ivan, 2026-12-09); ts_rank_cd ranks passages with more of the words higher.
    Quotes and minus signs are dropped. ponytail: no phrase or negation syntax until a case needs it."""
    words = [w for w in re.findall(r"\w+", query) if w.lower() != "or"]
    return " or ".join(words)


def search(client: httpx.Client, query: str, families: list[str]) -> list[dict]:
    """Candidates in the database's order (rank desc, content hash, ordinal, chunk id), each with its eligibility columns."""
    return send(client, "POST", "/rest/v1/rpc/rag_lexical_search",
                json={"p_query": or_query(query), "p_families": families, "p_limit": LIMIT}) or []

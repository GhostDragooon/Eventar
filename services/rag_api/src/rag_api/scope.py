"""Scope and span checks of the retrieval gate (Gate 2). Facts live in scope_v1.json (issuing body and validity period of each
source, with page and span; no body name appears in code). Pure functions of the query and the fetched rows."""

import json
import re
from functools import cache
from pathlib import Path

from rag_api.gate import GateFail
from rag_api.normalise import norm

TOP = 5


@cache
def config() -> dict:
    return json.loads(Path(__file__).with_name("scope_v1.json").read_text())


def _named_bodies(query: str, cfg: dict) -> tuple[set[str], bool]:
    """(ids of the corpus bodies the query names, whether it names an organisation outside the corpus)."""
    known = {b for b, v in cfg["bodies"].items() if any(re.search(rf"\b{re.escape(a)}\b", query, re.IGNORECASE) for a in v["aliases"])}
    aliases = {a.casefold() for v in cfg["bodies"].values() for a in v["aliases"]}
    unknown = False
    for m in re.finditer(cfg["body_pattern"], query):
        tokens = m.group().split()
        while tokens and tokens[0].casefold() in cfg["lead_words"]:  # a leading article or question word is not part of the name
            tokens.pop(0)
        name = " ".join(tokens)
        words = re.findall(r"\b[A-Z][\w&.-]*", name)[:-1]  # the last capitalised word is the suffix (Board, Council ...)
        if len(words) >= cfg["min_capitalised_words"] and name.casefold() not in aliases:  # exact alias, never a substring
            unknown = True
    return known, unknown


def _years(query: str, cfg: dict) -> list[int]:
    out = []
    for first, last in re.findall(cfg["year_pattern"], query):
        a = int(first)
        b = int(last) if len(last) == 4 else int(first[:2] + last) if last else a
        out += range(a, b + 1)
    return out


def check(query: str) -> None:
    """Out of scope when the query names an organisation outside the corpus, or a year no source of the named bodies covers."""
    cfg = config()
    known, unknown = _named_bodies(query, cfg)
    if unknown:
        raise GateFail("OUT_OF_SCOPE")
    windows = [(d["valid_from"], d["valid_to"] or 9999) for d in cfg["documents"]
               if d["valid_from"] is not None and (not known or d["body"] in known)]
    if any(not any(a <= y <= b for a, b in windows) for y in _years(query, cfg)):
        raise GateFail("OUT_OF_SCOPE")


def keys(query: str) -> list[str]:
    """Identifiers and years the query states. The answer must carry each in a top span."""
    return [norm(k) for p in config()["key_patterns"] for k in re.findall(p, query)]


def check_keys(query: str, rows: list[dict]) -> None:
    """Every key of the query is in at least one of the first TOP spans (section path and text, same normaliser)."""
    spans = [norm(" ".join(r["section_path"] or []) + " " + r["text"]).casefold() for r in rows[:TOP]]
    for k in keys(query):
        if not any(re.search(rf"(?<![\w.]){re.escape(k.casefold())}(?!\w|\.\d)", s) for s in spans):
            raise GateFail("KEY_NOT_IN_SPAN")

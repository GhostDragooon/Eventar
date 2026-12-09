"""Redacts a query before it reaches a retrieval trace (B9-S3-D)."""

import re

_PATTERNS = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+"), "[email]"),
    (re.compile(r"[A-Z]{1,2}\d{6}\(?[0-9A]\)?"), "[hkid]"),
    (re.compile(r"\d{6,}"), "[number]"),
]


def redact(query: str) -> str:
    for pattern, label in _PATTERNS:
        query = pattern.sub(label, query)
    return query

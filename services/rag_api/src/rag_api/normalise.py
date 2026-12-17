"""The one text normaliser (quotes, keys, canonical text, span checks): white space collapsed, a line-wrap gap after a hyphen closed."""

import re


def norm(text: str) -> str:
    return re.sub(r"(?<=\S-) (?=[a-z])", "", re.sub(r"\s+", " ", text or "").strip())

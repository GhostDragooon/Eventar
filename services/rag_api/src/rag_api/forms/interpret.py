"""Constrained local interpretation of a dossier source text (Gate 3). A local model (Ollama on this machine, never a remote host) is
asked, one dossier key at a time, only to COPY the words of the source that state it, under a JSON schema. It never writes a value:
the code checks the copy is a verbatim substring of the source (that gives the span), then derives the value by a strict parser for
the key's type. A null answer, a copy not in the source, or a copy the parser or the option list refuses abstains: the key goes to
REVIEW_REQUIRED and the form field stays blank. Same source and model give the same result (temperature 0, fixed seed)."""

import json
import re
from datetime import datetime
from urllib.parse import urlparse

import httpx

OLLAMA = "http://127.0.0.1:11434"
MODEL = "llama3.2:3b"
OPTIONS = {"temperature": 0, "seed": 0}
TYPES = {"string", "date", "time", "enum", "text_lines"}  # bool keys are ticks: the organiser ticks, so they are never interpreted
HINT = {"date": "a calendar date", "time": "a time of day", "enum": "one of: {enum}", "text_lines": "a list, one item per line", "string": "text"}


def keys_from_contract(contract: dict) -> dict[str, dict]:
    """Every dossier key the form needs, with its type, whether it is required, and its options. Rule-derived fields add their inputs."""
    keys: dict[str, dict] = {}
    for f in contract["fields"]:
        if f["source_class"] == "dossier":
            names = [f["provenance"]["source"]]
        elif f["source_class"] == "rule_derived":
            names = f["provenance"]["inputs"]
        else:
            continue
        for n in names:
            k = n.removeprefix("event_dossier:")
            t = {"decimal_hours": "time"}.get(f["value_type"], f["value_type"])
            e = keys.setdefault(k, {"type": t if f["source_class"] == "dossier" else "time", "required": False, "enum": f["options"], "label": f["label_anchor"]})
            e["required"] = e["required"] or not f["optional"]
            if lead := f["provenance"].get("strip_leading_option_of"):  # the form has a separate title box: a leading "Dr." in this value belongs there
                e["title_key"] = lead.removeprefix("event_dossier:")
    return {k: v for k, v in keys.items() if v["type"] in TYPES}


def _local(base: str) -> None:
    if urlparse(base).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError(f"interpretation runs on this machine only, not {base}")


def model_info(base: str = OLLAMA) -> dict:
    """What produced a run: the model name, its content digest as the local server reports it, and the sampling settings."""
    _local(base)
    tags = httpx.get(f"{base}/api/tags", timeout=30).json()["models"]
    return {"model": MODEL, "digest": next(m["digest"] for m in tags if m["name"] == MODEL), **OPTIONS}


def _chat(prompt: str, schema: dict, base: str) -> dict:
    _local(base)
    r = httpx.post(f"{base}/api/chat", timeout=300, json={"model": MODEL, "stream": False, "options": OPTIONS,
                                                           "messages": [{"role": "user", "content": prompt}], "format": schema})
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])


def _ask(source: str, key: str, spec: dict, base: str = OLLAMA) -> tuple[str, int, str | None, str | None] | None:
    """(copied words, their offset in `source`, the label of their line, the whole value after the label) or None. Two small questions: which line states the item, then which words of that line.
    The model sees one line for the second question, so it cannot copy from another place. A list (text_lines) is copied from the whole text."""
    name = key.replace(".", " ").replace("_", " ")
    item = f"{spec['label'] + ', ' if spec['label'] else ''}{name} ({HINT[spec['type']].format(enum=', '.join(spec['enum'] or []))})"
    if spec["type"] == "text_lines":
        q = _chat(f"Text:\n{source}\n\nItem: {item}.\nCopy, word for word, the lines that state this item, and nothing else. Answer null if the text does not state it.",
                  {"type": "object", "properties": {"quote": {"type": ["string", "null"]}}, "required": ["quote"], "additionalProperties": False}, base)["quote"]
        return (q, source.find(q), None, None) if q else None
    lines = source.split("\n")
    starts = [0]
    for x in lines[:-1]:
        starts.append(starts[-1] + len(x) + 1)
    n = _chat("Numbered lines:\n" + "\n".join(f"{i}: {x}" for i, x in enumerate(lines)) + f"\n\nWhich line gives: {item}?\nAnswer with the line number, or null when no line gives it.",
              {"type": "object", "properties": {"line": {"type": ["integer", "null"], "minimum": 0, "maximum": len(lines) - 1}}, "required": ["line"], "additionalProperties": False}, base)["line"]
    if n is None:
        return None
    q = _chat(f"Example. Line: 'City: Paris'. Item: city. Answer: Paris\nExample. Line: 'Held on 3 May 2031 at the hall'. Item: date. Answer: 3 May 2031\n\nLine: {lines[n]}\nItem: {item}\n"
              "Answer with the value only, copied exactly from the line, without its label. Answer null if the line does not state it.",
              {"type": "object", "properties": {"answer": {"type": ["string", "null"]}}, "required": ["answer"], "additionalProperties": False}, base)["answer"]
    i = lines[n].find(q) if q else -1
    label, _, rest = lines[n].partition(":")
    return (q, starts[n] + i if i >= 0 else -1, label if rest else "", rest.strip() if rest else None) if q else None


def _typed(quote: str, spec: dict) -> str | None:
    t = spec["type"]
    if t == "date":
        for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
            try:
                return datetime.strptime(quote.strip(), fmt).strftime("%Y-%m-%d")
            except ValueError:
                pass
        return None
    if t == "time":
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", quote.strip())
        return f"{int(m[1]):02d}:{m[2]}" if m and int(m[1]) < 24 and int(m[2]) < 60 else None
    if t == "enum":
        return next((o for o in spec["enum"] if o.casefold() == quote.strip().casefold()), None)
    return quote.strip() or None


def _names(label: str, key: str, spec: dict) -> bool:
    """Does the label of the chosen line name the item? A word of it shares its first four letters with a word of the item. A numbered key
    (day2.start, speaker1.name) also needs the same number and the same last word in the label: "Day 2 start" is not day1.start."""
    words = lambda t: {w[:4] for w in re.findall(r"[a-z]{3,}", t.casefold())}
    if (nums := re.findall(r"\d+", key)) and (re.findall(r"\d+", label) != nums or key.rpartition(".")[2][:4] not in label.casefold()):
        return False
    return bool(words(label) & words(f"{spec['label']} {key}"))


def _split_title(source: str, dossier: dict, review: dict, key: str, tk: str, titles: list[str]) -> None:
    """A name stated as "Dr. Ann Lee" fills the title key "Dr." and the name key "Ann Lee", each with its own span inside the verified quote."""
    v, sp = dossier[key]["value"], dossier[key]["span"]
    title = next((t for t in titles if v.startswith(t + " ") and v[len(t):].strip()), None)
    if title is None:
        return
    base = sp["quote_start"] + source[sp["quote_start"]:sp["quote_end"]].index(v)
    name = v[len(title):].lstrip()
    dossier[tk] = {"value": title, "span": {**sp, "loc": tk, "quote_start": base, "quote_end": base + len(title)}}
    dossier[key] = {"value": name, "span": {**sp, "quote_start": base + len(v) - len(name), "quote_end": base + len(v)}}
    review.pop(tk, None)


def resolved_none(source: str, contract: dict, doc: str) -> list[dict]:
    """RESOLVED_NONE: the source itself says a field does not apply ("No attachments." or "Attachments: none" as a whole line). The field stays blank,
    and the span proves the statement. Silence is not a statement: a source that never mentions the item resolves nothing."""
    out = []
    for f in contract["fields"]:
        if lab := f.get("none_label"):
            m = re.search(rf"(?im)^[ \t]*(?:(?:there (?:are|is) )?no {lab}s?|{lab}s?[ \t]*:[ \t]*(?:none|nil|n/a|not applicable))[ \t]*\.?[ \t]*$", source)
            if m:
                q = m.group(0)
                lead = len(q) - len(q.lstrip())
                out.append({"field": f["id"], "doc": doc, "quote": q.strip(), "quote_start": m.start() + lead, "quote_end": m.start() + lead + len(q.strip())})
    return out


def interpret(source: str, keys: dict[str, dict], doc: str, ask=_ask) -> tuple[dict, dict]:
    """(dossier {key: {value, span}}, review {key: reason}). Every key left blank for a reason is in `review` (REVIEW_REQUIRED); a key the
    source does not state is in `review` only when the form requires it."""
    dossier, review, claimed = {}, {}, {}
    for key, spec in keys.items():
        got = ask(source, key, spec)
        if not got or not got[0].strip():
            if spec["required"]:
                review[key] = "not_stated"
            continue
        quote, start, label, rest = got
        if label is not None and not _names(label, key, spec):  # the model picked a line whose label is about something else
            review[key] = "label_does_not_name_item"
        elif spec["type"] in ("date", "time", "enum") and rest is not None and quote.strip() != rest:  # "5:45" out of "5:45 pm" is a different value
            review[key] = "quote_not_whole_value"
        elif start < 0 or source[start:start + len(quote)] != quote:
            review[key] = "quote_not_in_source"
        elif (value := _typed(quote, spec)) is None:
            review[key] = f"not_a_valid_{spec['type']}"
        else:
            dossier[key] = {"value": value, "span": {"doc": doc, "loc": key, "quote_start": start, "quote_end": start + len(quote)}}
            claimed.setdefault((start, start + len(quote)), []).append(key)
    for key, spec in keys.items():
        if key in dossier and (tk := spec.get("title_key")) and tk not in dossier:
            _split_title(source, dossier, review, key, tk, keys[tk]["enum"])
    for twins in (k for k in claimed.values() if len(k) > 1):  # two keys cannot both be stated by the very same words: one of them is a mis-pick, so none is filled
        for key in twins:
            del dossier[key]
            review[key] = "same_words_as_another_key"
    return dossier, review

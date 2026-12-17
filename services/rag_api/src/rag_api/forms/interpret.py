"""Constrained local interpretation of a dossier source text (Gate 3). A local model (Ollama on this machine, never a remote host) is
asked, one dossier key at a time, only to COPY the words of the source that state it, under a JSON schema. It never writes a value:
the code checks the copy is a verbatim substring of the source (that gives the span), then derives the value by a strict parser for
the key's type. A null answer, a copy not in the source, or a copy the parser or the option list refuses abstains: the key goes to
REVIEW_REQUIRED and the form field stays blank. Same source and model give the same result (temperature 0, fixed seed)."""

import json
import re
from datetime import datetime
from typing import NamedTuple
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
            if f["source_class"] == "dossier" and "aliases" in f:  # label wording the contract accepts for this key: candidate lines come from it
                e["aliases"] = {_label(a)[0] for a in f["aliases"] + (f.get("split") or {}).get("labels", [])}
                e["split"] = f.get("split") and {"labels": {_label(a)[0] for a in f["split"]["labels"]}, "part": f["split"]["part"]}
            if lead := f["provenance"].get("strip_leading_option_of"):  # the form has a separate title box: a leading "Dr." in this value belongs there
                e["title_key"] = lead.removeprefix("event_dossier:")
    return {k: v for k, v in keys.items() if v["type"] in TYPES}


def _label(text: str) -> tuple[str, int | None]:
    """(letters of a label, lower case, one space between words; its first number or None). "Speaker 1 name" is ("speaker name", 1)."""
    n = re.search(r"\d+", text)
    return " ".join(re.sub(r"[^a-z]+", " ", text.casefold()).split()), int(n[0]) if n else None


class Row(NamedTuple):
    line: int
    label: str
    number: int | None
    rest: str  # the text after the colon, stripped
    start: int  # where `rest` starts in the source
    end: int


LABELLED = re.compile(r"^[ \t]*([A-Za-z][^:\n]{0,40}?)[ \t]*:(?:[ \t]+|$)")  # a colon inside a time (18:30) is not a label


def _rows(source: str) -> tuple[list[Row], list[str], list[int]]:
    lines, starts, rows, at = source.split("\n"), [], [], 0
    for i, line in enumerate(lines):
        starts.append(at)
        at += len(line) + 1
        if m := LABELLED.match(line):
            rest = line[m.end():].rstrip()
            rows.append(Row(i, *_label(m[1]), rest, starts[i] + m.end(), starts[i] + m.end() + len(rest)))
    return rows, lines, starts


def _candidates(key: str, spec: dict, rows: list[Row]) -> list[Row]:
    """Lines whose whole label is one the contract lists for this key. A numbered key (day2.date, speaker1.name) takes the lines labelled with
    its number; with none, the nth unnumbered match in source order."""
    hits = [r for r in rows if r.label in spec["aliases"]]
    if not (n := re.search(r"\d+", key)):
        return hits
    return [r for r in hits if r.number == int(n[0])] or [r for r in hits if r.number is None][int(n[0]) - 1:int(n[0])]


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
    only = spec.get("only") or range(len(lines))  # candidate lines from the contract's aliases: the model sees these and no others
    n = _chat("Numbered lines:\n" + "\n".join(f"{i}: {lines[i]}" for i in only) + f"\n\nWhich line gives: {item}?\nAnswer with the line number, or null when no line gives it.",
              {"type": "object", "properties": {"line": {"enum": [*only, None]}}, "required": ["line"], "additionalProperties": False}, base)["line"]
    if n is None:
        return None
    q = _chat(f"Example. Line: 'City: Paris'. Item: city. Answer: Paris\nExample. Line: 'Held on 3 May 2031 at the hall'. Item: date. Answer: 3 May 2031\n\nLine: {lines[n]}\nItem: {item}\n"
              "Answer with the value only, copied exactly from the line, without its label. Answer null if the line does not state it.",
              {"type": "object", "properties": {"answer": {"type": ["string", "null"]}}, "required": ["answer"], "additionalProperties": False}, base)["answer"]
    i = lines[n].find(q) if q else -1
    label, _, rest = lines[n].partition(":")
    return (q, starts[n] + i if i >= 0 else -1, label if rest else "", rest.strip() if rest else None) if q else None


WEEKDAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\.?"
DATE = r"\d{4}-\d{2}-\d{2}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\.?\s+\d{4}"
DATE_LINE = re.compile(rf"\s*(?:({WEEKDAY})\s*,?\s*)?({DATE})(?:\s*,?\s*({WEEKDAY}))?\s*", re.IGNORECASE)
NOTHING = {"", "none", "nil", "n/a", "na", "not applicable", "-", "–"}
CLOCK = r"(\d{1,2}):(\d{2})"
TIMES = re.compile(rf"\s*(?:(?:from|at|starts?|ends?|until)\s+)?{CLOCK}\s*(?:(?:to|until|-|–|—)\s*{CLOCK})?\s*(?:hrs|hours)?\s*", re.IGNORECASE)


def _date(text: str) -> tuple[str, int, int] | str | None:
    """(ISO date, where the date sits in `text`, end) when `text` is only a date, with a weekday before or after it allowed. A weekday that is not that
    date's weekday gives the reason "weekday_does_not_match_date"; anything else gives None."""
    if not (m := DATE_LINE.fullmatch(text)):
        return None
    day = re.sub(r"(?<=\d)(st|nd|rd|th)|\.", "", " ".join(m[2].split()))
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            d = datetime.strptime(day, fmt)
        except ValueError:
            continue
        wd = m[1] or m[3]
        return "weekday_does_not_match_date" if wd and wd[:3].casefold() != d.strftime("%a").casefold() else (d.strftime("%Y-%m-%d"), m.start(2), m.end(2))
    return None


def _clocks(text: str) -> list[tuple[str, int, int]] | None:
    """[(HH:MM, start, end)] of the one or two clock times that make up `text` ("19:00", "19:00 to 21:00"), nothing else, or None."""
    m = TIMES.fullmatch(text)
    out = [(f"{int(m[i]):02d}:{m[i + 1]}", m.start(i), m.end(i + 1)) for i in (1, 3) if m and m[i]]
    return out if out and all(int(h) < 24 and int(mm) < 60 for h, mm in (x[0].split(":") for x in out)) else None


def _typed(quote: str, spec: dict) -> str | None:
    t = spec["type"]
    if t == "date":
        d = _date(quote)
        return d[0] if isinstance(d, tuple) else None
    if t == "time":
        c = _clocks(quote)
        return c[0][0] if c and len(c) == 1 else None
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


def _items(text: str, base: int) -> list[tuple[int, int]]:
    """Spans of the comma-separated items of `text`, a comma inside brackets not counted."""
    return [(base + m.start() + len(m[0]) - len(m[0].lstrip()), base + m.end() - len(m[0]) + len(m[0].rstrip()))
            for m in re.finditer(r"(?:[^,(\[]|\([^)]*\)|\[[^\]]*\])+", text) if m[0].strip()]


def _parse(row: Row, key: str, spec: dict, source: str, lines: list[str], starts: list[int]) -> tuple[str, int, int] | str | None:
    """(value, start, end) read from one candidate line by the type's strict parser, a reason it was refused, or None when the line holds no such part."""
    a, b, t = row.start, row.end, spec["type"]
    if t == "text_lines":  # the lines under the label, up to the blank line
        last = row.line
        while last + 1 < len(lines) and lines[last + 1].strip():
            last += 1
        a = row.start if row.rest else starts[row.line + 1] if row.line + 1 < len(lines) else len(source)
        b = starts[last] + len(lines[last].rstrip())
        return (source[a:b], a, b) if b > a else None
    if (sp := spec.get("split")) and row.label in sp["labels"]:  # "Name, Post, Organisation": the part by position
        items, part = _items(row.rest, row.start), sp["part"]
        i = int(part.rstrip(":"))
        if i >= len(items):
            return None
        a, b = items[i][0], items[-1][1] if part.endswith(":") else items[i][1]
    text = source[a:b]
    if t == "date":
        d = _date(text)
        return (d[0], a + d[1], a + d[2]) if isinstance(d, tuple) else d or "not_a_valid_date"
    if t == "time":
        c, end = _clocks(text), key.rpartition(".")[2]
        if c and len(c) == 2:
            return (c[0][0], a + c[0][1], a + c[0][2]) if end == "start" else (c[1][0], a + c[1][1], a + c[1][2])
        stems = ("start", "begin", "commenc") if end == "start" else ("end", "finish")
        return (c[0][0], a + c[0][1], a + c[0][2]) if c and any(w.startswith(stems) for w in row.label.split()) else "not_a_valid_time"
    if t == "enum":
        norm = lambda x: " ".join(re.sub(r"[\W_]+", " ", x.casefold()).split())
        v = next((o for o in spec["enum"] if norm(o) == norm(text)), None)
        return (v, a, b) if v else "not_a_valid_enum"
    if text.strip().casefold().rstrip(".") in NOTHING:  # "Sponsor: none" states that there is no sponsor, not a sponsor called none
        return None
    return (text.strip(), a + len(text) - len(text.lstrip()), b - len(text) + len(text.rstrip())) if text.strip() else None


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
            m = re.search(rf"(?im)^[ \t]*(?P<q>(?:there (?:are|is) )?no {lab}s?|{lab}s?[ \t]*:[ \t]*(?:none|nil|n/a|not applicable))[ \t]*\.?[ \t]*$", source)
            if m:
                out.append({"field": f["id"], "doc": doc, "quote": m["q"], "quote_start": m.start("q"), "quote_end": m.end("q")})
    return out


def _checked(source: str, key: str, spec: dict, got, rows: list[Row] | None) -> tuple[str, int, int] | str | None:
    """The model's copy through the guards: (value, start, end), the reason it was refused, or None when it stated nothing. With candidate `rows` the line
    label is already one the contract lists, so the label-names-the-item guard is replaced by: the copy sits on one of those lines."""
    if not got or not got[0].strip():
        return None
    quote, start, label, rest = got
    if rows is None and label is not None and not _names(label, key, spec):  # the model picked a line whose label is about something else
        return "label_does_not_name_item"
    if rows is not None and not any(r.start <= start and start + len(quote) <= r.end for r in rows):
        return "not_on_a_candidate_line"
    if spec["type"] in ("date", "time", "enum") and rest is not None and quote.strip() != rest:  # "5:45" out of "5:45 pm" is a different value
        return "quote_not_whole_value"
    if start < 0 or source[start:start + len(quote)] != quote:
        return "quote_not_in_source"
    return (v, start, start + len(quote)) if (v := _typed(quote, spec)) is not None else f"not_a_valid_{spec['type']}"


def interpret(source: str, keys: dict[str, dict], doc: str, ask=_ask) -> tuple[dict, dict]:
    """(dossier {key: {value, span}}, review {key: reason}). Every key left blank for a reason is in `review` (REVIEW_REQUIRED); a key the
    source does not state is in `review` only when the form requires it. A key with `aliases` (the contract's wording for it) reads only the lines
    labelled so: one such line is parsed by the type's strict parser with no model call, several go to the model (those lines only), none is not stated.
    A key without aliases asks the model over the whole text."""
    dossier, review, claimed = {}, {}, {}
    rows, lines, starts = _rows(source)
    for key, spec in keys.items():
        if "aliases" not in spec:
            res = _checked(source, key, spec, ask(source, key, spec), None)
        elif len(cands := _candidates(key, spec, rows)) == 1:
            res = _parse(cands[0], key, spec, source, lines, starts)
        else:
            res = _checked(source, key, spec, ask(source, key, {**spec, "only": [r.line for r in cands]}), cands) if cands else None
        if res is None:
            if spec["required"]:
                review[key] = "not_stated"
        elif isinstance(res, str):
            review[key] = res
        else:
            value, start, end = res
            dossier[key] = {"value": value, "span": {"doc": doc, "loc": key, "quote_start": start, "quote_end": end}}
            claimed.setdefault((start, end), []).append(key)
    for key, spec in keys.items():
        if key in dossier and (tk := spec.get("title_key")) and tk not in dossier:
            _split_title(source, dossier, review, key, tk, keys[tk]["enum"])
    for twins in (k for k in claimed.values() if len(k) > 1):  # two keys cannot both be stated by the very same words: one of them is a mis-pick, so none is filled
        for key in twins:
            del dossier[key]
            review[key] = "same_words_as_another_key"
    return dossier, review

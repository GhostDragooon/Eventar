"""Field-map metrics, rules R3.5 of docs/plans/2026-08-29-rag-execution-plan.md.

Each metric takes list[(GoldMap, PredictedMap)], pools counts over the templates, and gives None when nothing is eligible.
"""

from rag_api.forms.models import FieldSpec, GoldMap, PredictedMap, Rect

IOU_MIN = 0.5


def _iou(a: Rect, b: Rect) -> float:
    w = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    h = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    if w <= 0 or h <= 0:
        return 0.0
    inter = w * h
    return inter / (a.w * a.h + b.w * b.h - inter)


def _overlap(method: str, g: FieldSpec, p: FieldSpec) -> float:
    """0.0 means no match."""
    if g.page != p.page:
        return 0.0
    if method == "acroform":
        return 1.0 if g.pdf_field_name is not None and g.pdf_field_name == p.pdf_field_name else 0.0
    if g.rect is None or p.rect is None:
        return 0.0
    # Round so float noise cannot push an exact 0.5, or a mathematical tie, to the wrong side.
    iou = round(_iou(g.rect, p.rect), 9)
    return iou if iou >= IOU_MIN else 0.0


def match_fields(gold: GoldMap, predicted: PredictedMap) -> dict[str, str]:
    """gold field_key -> predicted field_key. Greedy: highest overlap first, ties by gold then predicted order."""
    pairs = []
    for gi, g in enumerate(gold.fields):
        for pi, p in enumerate(predicted.fields):
            score = _overlap(gold.fill_method, g, p)
            if score > 0:
                pairs.append((-score, gi, pi))
    matched, used = {}, set()
    for _, gi, pi in sorted(pairs):
        gk, pk = gold.fields[gi].field_key, predicted.fields[pi].field_key
        if gk not in matched and pk not in used:
            matched[gk] = pk
            used.add(pk)
    return matched


def _ratio(hit: int, total: int) -> float | None:
    return hit / total if total else None


def _condition_agrees(g: FieldSpec, p: FieldSpec, matched: dict[str, str]) -> bool:
    if g.condition is None or p.condition is None:
        return g.condition is None and p.condition is None
    return g.condition.equals == p.condition.equals and matched.get(g.condition.field_key) == p.condition.field_key


def _agrees(g: FieldSpec, p: FieldSpec, matched: dict[str, str]) -> bool:
    return (
        g.field_type == p.field_type
        and g.required == p.required
        and g.value_source == p.value_source
        and _condition_agrees(g, p, matched)
    )


def field_extraction_recall(pairs: list[tuple[GoldMap, PredictedMap]]) -> float | None:
    hit = sum(len(match_fields(g, p)) for g, p in pairs)
    return _ratio(hit, sum(len(g.fields) for g, _ in pairs))


def field_map_accuracy(pairs: list[tuple[GoldMap, PredictedMap]]) -> float | None:
    hit = 0
    for g, p in pairs:
        matched = match_fields(g, p)
        by_key = {f.field_key: f for f in p.fields}
        hit += sum(_agrees(f, by_key[matched[f.field_key]], matched) for f in g.fields if f.field_key in matched)
    return _ratio(hit, sum(len(g.fields) for g, _ in pairs))


def citation_coverage(pairs: list[tuple[GoldMap, PredictedMap]]) -> float | None:
    hit = total = 0
    for g, p in pairs:
        matched = match_fields(g, p)
        cited = {c.field_key for c in p.citations if c.review_status == "approved" and c.verbatim}
        needing = [f.field_key for f in g.fields if f.needs_citation]
        total += len(needing)
        hit += sum(k in matched and matched[k] in cited for k in needing)
    return _ratio(hit, total)


def citation_support_rate(pairs: list[tuple[GoldMap, PredictedMap]]) -> float | None:
    cites = [c for _, p in pairs for c in p.citations]
    return _ratio(sum(c.verbatim and c.supports is True for c in cites), len(cites))


def citation_verbatim(pairs: list[tuple[GoldMap, PredictedMap]]) -> float | None:
    cites = [c for _, p in pairs for c in p.citations]
    return _ratio(sum(c.verbatim for c in cites), len(cites))


METRICS = {
    "field_extraction_recall": field_extraction_recall,
    "field_map_accuracy": field_map_accuracy,
    "citation_coverage": citation_coverage,
    "citation_support_rate": citation_support_rate,
    "citation_verbatim": citation_verbatim,
}

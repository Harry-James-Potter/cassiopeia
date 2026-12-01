"""Search over the index: full text (French analyzer + synonyms) combined with
structured filters (transaction, price, largest space, match verdicts, watch,
distance). A request in plain words is turned into filters by Claude when it
is enabled, otherwise by the rules below."""
from __future__ import annotations

import re

from .alerts import fmt_m2, fmt_price
from .textnorm import fold

_PRICE = re.compile(r"(?:max(?:imum)?|moins de|budget|jusqu'?a|under|below|<=?)\s*:?\s*(\d+(?:[.,]\d+)?)\s*"
                    r"(k|m|000|€|euros?|eur)?(?![a-z0-9])")
_SPACE = re.compile(r"(\d{2,3})\s?m2(?![a-z0-9])")
_STOP = r"(?=\s+(?:max|moins|budget|under|below|avec|with|et|and)\b|[,.;]|$)"
_RADIUS = re.compile(r"(\d{1,3})\s?km\s+(?:autour de|autour d'|de|d'|around|from|near|of)\s*([a-z0-9' -]+?)" + _STOP)
_NEAR = re.compile(r"(?:pres de|proche de|autour de|near|around)\s+([a-z0-9' -]+?)" + _STOP)
_RENT_WORDS = re.compile(r"(?<![a-z])(?:louer|location|loyer|rent|renting|a louer)(?![a-z])")
_BUY_WORDS = re.compile(r"(?<![a-z])(?:acheter|achat|buy|buying|a vendre|vente)(?![a-z])")

TEXT_FIELDS = ["title^2", "description", "snippet", "analysis.summary^2", "analysis.pros", "analysis.cons",
               "analysis.questions_for_agent"]


def parse_nl_query(text: str) -> dict:
    q = fold(text or "")
    out = {"keywords": "", "transaction": "any", "min_space_m2": None, "max_price": None, "near": None,
           "radius_km": None, "kind": "any", "verdicts": []}

    def cut(m):
        return q[:m.start()] + " " + q[m.end():]

    if _RENT_WORDS.search(q):
        out["transaction"] = "rent"
    elif _BUY_WORDS.search(q):
        out["transaction"] = "buy"
    for m in _PRICE.finditer(q):
        value, unit = float(m.group(1).replace(",", ".")), (m.group(2) or "")
        value *= {"k": 1e3, "000": 1e3, "m": 1e6}.get(unit, 1)
        if value >= (200 if out["transaction"] == "rent" else 20_000):
            out["max_price"] = int(value)
            q = cut(m)
            break
    if m := _RADIUS.search(q):
        out["radius_km"], out["near"] = float(m.group(1)), m.group(2).strip()
        q = cut(m)
    elif m := _NEAR.search(q):
        out["near"], out["radius_km"] = m.group(1).strip(), 30.0
        q = cut(m)
    if m := _SPACE.search(q):
        out["min_space_m2"] = float(m.group(1))
        q = cut(m)
    if re.search(r"a convertir|a amenager|convertible|to convert", q):
        out["kind"] = "convertible"
    q = _RENT_WORDS.sub(" ", _BUY_WORDS.sub(" ", q))
    out["keywords"] = " ".join(q.split())
    return out


def build_filters(min_space_m2=None, max_price=None, verdicts=None, kind=None, near_point=None, radius_km=None,
                  days=None, include_rejected=False, statuses=None, transaction=None, watch=None) -> list[dict]:
    filters = []
    if transaction and transaction != "any":
        filters.append({"term": {"transaction": transaction}})
    if min_space_m2:
        filters.append({"range": {"largest_space_m2": {"gte": min_space_m2}}})
    if max_price:
        filters.append({"bool": {"should": [{"range": {"price": {"lte": max_price}}},
                                            {"bool": {"must_not": {"exists": {"field": "price"}}}}],
                                 "minimum_should_match": 1}})
    if watch:
        inner = [{"term": {"matches.watch": watch}}]
        if verdicts:
            inner.append({"terms": {"matches.verdict": list(verdicts)}})
        filters.append({"nested": {"path": "matches", "query": {"bool": {"filter": inner}}}})
    elif verdicts:
        filters.append({"terms": {"best_verdict": list(verdicts)}})
    if kind and kind != "any":
        filters.append({"term": {"largest_space_kind": kind}})
    if near_point and radius_km:
        filters.append({"geo_distance": {"distance": f"{float(radius_km):g}km", "location": near_point}})
    if days:
        filters.append({"range": {"first_seen": {"gte": f"now-{int(days)}d/d"}}})
    if statuses:
        filters.append({"terms": {"status": list(statuses)}})
    elif not include_rejected:
        filters.append({"bool": {"must_not": {"term": {"status": "rejected"}}}})
    return filters


def watch_sort(watch: str | None) -> list:
    """Best match first: for one watch, its own score; otherwise the best score over all watches."""
    if watch:
        return [{"matches.score": {"order": "desc", "mode": "max",
                                   "nested": {"path": "matches", "filter": {"term": {"matches.watch": watch}}}}},
                {"first_seen": {"order": "desc"}}]
    return [{"best_score": {"order": "desc", "missing": "_last"}}, {"first_seen": {"order": "desc"}}]


def build_query(keywords: str = "", size: int = 15, watch=None, **filters) -> dict:
    must = [{"multi_match": {"query": keywords, "fields": TEXT_FIELDS}}] if keywords else []
    query = {"bool": {"must": must or [{"match_all": {}}], "filter": build_filters(watch=watch, **filters)}}
    body = {"size": size, "_source": {"excludes": ["embedding", "description", "snippet", "price_history",
                                                   "facts.spaces", "analysis.spaces", "analysis.evaluations"]}}
    if keywords:  # relevance first, nudged by the match score
        body["query"] = {"function_score": {"query": query, "boost_mode": "sum",
                                            "field_value_factor": {"field": "best_score", "modifier": "log1p",
                                                                   "missing": 0}}}
    else:
        body["query"] = query
        body["sort"] = watch_sort(watch)
    return body


def format_hit(hit: dict) -> str:
    d = hit.get("_source", {})
    rent = d.get("transaction") == "rent"
    space = (f"{d.get('largest_space_label')} {fmt_m2(d['largest_space_m2'])}" if d.get("largest_space_m2")
             else (fmt_m2(d["surface_m2"]) if d.get("surface_m2") else "size ?"))
    price = fmt_price(d["price"], rent) if d.get("price") else "?"
    where = d.get("city") or ""
    if d.get("postcode"):
        where = f"{where} ({d['postcode']})".strip()
    return (f"{d.get('best_score', 0):>3}  {d.get('best_verdict', '?'):<8} {space:<24} {price:>15}  {where}\n"
            f"     {d.get('url', '')}   [{hit.get('_id', '')}]")

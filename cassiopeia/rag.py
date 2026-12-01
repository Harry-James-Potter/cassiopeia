"""RAG over your listings.

1. Plan: Claude turns the question into filters + a search phrase.
2. Retrieve: BM25 (French analyzer, synonyms) and kNN on embeddings, run with
   the same filters and merged with reciprocal rank fusion (done here, so it
   works with the free Elasticsearch licence), plus your best matches at half
   weight so broad questions still see them.
3. Answer: Claude answers from the retrieved listings only, citing them by id."""
from __future__ import annotations

from .alerts import describe, fmt_m, fmt_m2, fmt_price
from .commute import commute_line
from .embeddings import EmbeddingError
from .market import market_line
from .matching import SYMBOL
from .search import TEXT_FIELDS, build_filters, parse_nl_query, watch_sort

_EXCLUDE = ["embedding", "price_history", "facts.spaces", "analysis.spaces", "analysis.evaluations"]


def _hits(data: dict) -> list[dict]:
    return data.get("hits", {}).get("hits", [])


def rrf(rankings: list[list[dict]], k: int = 60, weights: list[float] | None = None) -> list[dict]:
    """Reciprocal rank fusion: a listing ranked well by either method rises."""
    scores: dict[str, float] = {}
    first: dict[str, dict] = {}
    for ranking, weight in zip(rankings, weights or [1.0] * len(rankings)):
        for rank, hit in enumerate(ranking):
            scores[hit["_id"]] = scores.get(hit["_id"], 0.0) + weight / (k + rank + 1)
            first.setdefault(hit["_id"], hit)
    return [{**first[i], "_rrf": round(scores[i], 5)} for i in sorted(scores, key=scores.get, reverse=True)]


class Retriever:
    def __init__(self, es, embedder=None, log=print):
        self.es, self.embedder, self.log = es, embedder, log

    def search(self, text: str, filters: list, size: int = 10, watch: str | None = None,
               prior: bool = False) -> list[dict]:
        """prior=True also ranks by match score (at half weight), so a broad question
        ("which one first?") still sees your best listings, not just keyword hits."""
        source = {"excludes": _EXCLUDE}
        best = {"size": size, "_source": source, "query": {"bool": {"filter": filters}}, "sort": watch_sort(watch)}
        if not text.strip():
            return _hits(self.es.search(best))
        bm25 = {"size": size * 2, "_source": source,
                "query": {"bool": {"must": [{"multi_match": {"query": text, "fields": TEXT_FIELDS}}],
                                   "filter": filters}}}
        rankings, weights = [_hits(self.es.search(bm25))], [1.0]
        if self.embedder is not None:
            try:
                vector = self.embedder.embed([text], kind="query")[0]
                rankings.append(_hits(self.es.knn(vector, size * 2, filters, source)))
                weights.append(1.0)
            except EmbeddingError as e:
                self.log(f"embeddings unavailable ({e}), keyword search only")
        if prior:
            rankings.append(_hits(self.es.search(best)))
            weights.append(0.5)
        return rrf(rankings, weights=weights)[:size]


def context_block(hit: dict) -> str:
    """One listing, compact, for Claude."""
    d = hit.get("_source", {})
    a = d.get("analysis") or {}
    prop = a.get("property") or {}
    rent = d.get("transaction") == "rent"
    facts = [d.get("transaction") or "", fmt_price(d["price"], rent) if d.get("price") else "price ?", describe(d),
             f"land {fmt_m2(d['land_m2'])}" if d.get("land_m2") else "",
             f"energy {prop['energy_class']}" if prop.get("energy_class") not in (None, "unknown") else "",
             f"condition {prop['condition']}" if prop.get("condition") not in (None, "unknown") else "",
             f"status {d['status']}" if d.get("status") not in (None, "new") else ""]
    lines = [f"[{hit['_id']}] {d.get('title', '')}".strip(), " · ".join(x for x in facts if x)]
    if d.get("largest_space_m2"):
        space = f"Largest space: {d.get('largest_space_label')} {fmt_m2(d['largest_space_m2'])}"
        if (d.get("facts") or {}).get("ceiling_m"):
            space += f", ceiling {fmt_m(d['facts']['ceiling_m'])}"
        lines.append(space)
    for m in d.get("matches") or []:
        checks = ", ".join(f"{SYMBOL.get(r['status'], '?')} {r['text'][:50]}" for r in m.get("requirements") or [])
        lines.append(f"Watch '{m.get('name')}': {m.get('score')}/100 ({m.get('verdict')}){': ' + checks if checks else ''}")
    for line in (market_line(d.get("market")), commute_line(d.get("commute") or [])):
        if line:
            lines.append(line)
    for label, key in (("Summary", "summary"), ("Pros", "pros"), ("Cons", "cons"), ("Red flags", "red_flags")):
        value = a.get(key)
        if value:
            lines.append(f"{label}: {value if isinstance(value, str) else '; '.join(value)}")
    if d.get("status_note"):
        lines.append(f"User's note: {d['status_note']}")
    if not a:
        lines.append("Text: " + (d.get("description") or d.get("snippet") or "")[:700])
    lines.append(f"URL: {d.get('url', '')}")
    return "\n".join(lines)


class Assistant:
    def __init__(self, cfg, es, llm=None, embedder=None, geo=None, log=print):
        self.cfg, self.es, self.llm, self.geo, self.log = cfg, es, llm, geo, log
        self.retriever = Retriever(es, embedder, log)

    def plan(self, question: str) -> dict:
        plan = (self.llm.parse_query(question) if self.llm else None) or parse_nl_query(question)
        return {"keywords": "", "transaction": "any", "min_space_m2": None, "max_price": None, "near": None,
                "radius_km": None, "kind": "any", "verdicts": [], **{k: v for k, v in plan.items() if v is not None}}

    def ask(self, question: str, size: int = 8) -> dict:
        plan = self.plan(question)
        point = self.geo.resolve_place(plan["near"]) if (self.geo and plan.get("near")) else None
        filters = build_filters(min_space_m2=plan["min_space_m2"], max_price=plan["max_price"],
                                verdicts=plan["verdicts"], kind=plan["kind"], near_point=point,
                                radius_km=plan["radius_km"] or (30 if point else None),
                                transaction=plan["transaction"])
        text = plan["keywords"] or question
        hits = self.retriever.search(text, filters, size, prior=True)
        if not hits and len(filters) > 1:  # too strict: keep only "not rejected" and try again
            hits = self.retriever.search(text, build_filters(), size, prior=True)
        answer = None
        if self.llm and hits:
            answer = self.llm.answer(question, "\n\n".join(context_block(h) for h in hits), self.cfg.me.profile)
            if answer is None:
                self.log(f"Claude unavailable ({self.llm.last_error})")
        elif self.llm:
            answer = "No listing in the index matches this yet."
        return {"answer": answer, "hits": hits, "plan": plan}

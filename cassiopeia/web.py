"""The web app: a JSON API (also meant for the future iOS app) and a single-page UI.

GET  /api/watches
GET  /api/listings?watch=<id>&q=&verdict=strong,possible,unknown&status=new&sort=score|new|price&transaction=rent
GET  /api/listings/<id>
POST /api/ask                  {"question": "..."}
POST /api/listings/<id>/status {"status": "rejected", "note": "too noisy"}
POST /api/add                  {"url": "...", "text": "optional pasted description"}

Every /api call needs the access code (header "Authorization: Bearer <code>"):
env CASSIOPEIA_WEB_TOKEN, or the one generated in data/web_token.txt (shown in the logs)."""
from __future__ import annotations

import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .commute import commute_line
from .config import secret
from .market import market_line
from .matching import requirement_items
from .search import build_filters, watch_sort

STATIC = Path(__file__).parent / "static"
_EXCLUDE = ["embedding", "description", "snippet", "facts.spaces", "analysis.spaces", "analysis.evaluations"]


def web_token(cfg) -> str:
    token = secret(cfg.web.token_env)
    if token:
        return token
    path = Path(cfg.data_dir) / "web_token.txt"
    try:
        return path.read_text().strip()
    except OSError:
        token = secrets.token_urlsafe(12)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(token)
        return token


def watch_info(w) -> dict:
    return {"id": w.id, "name": w.name or w.id, "transaction": w.transaction, "min_score": w.min_score,
            "requirements": requirement_items(w), "fit_object": w.fit_object or None,
            "filters": {"types": w.types, "max_price": w.max_price or None, "min_surface_m2": w.min_surface_m2 or None,
                        "min_rooms": w.min_rooms or None, "center": w.center or None, "radius_km": w.radius_km or None,
                        "postcode_prefixes": w.postcode_prefixes}}


def card(hit: dict, watch_id: str | None = None) -> dict:
    """What a client needs to show one listing."""
    d = hit.get("_source", {})
    a = d.get("analysis") or {}
    prop = a.get("property") or {}
    matches = d.get("matches") or []
    match = next((m for m in matches if m.get("watch") == watch_id), None) if watch_id else None
    match = match or max(matches, key=lambda m: m.get("score", 0), default=None)
    space = d.get("largest_space") or {}
    return {
        "id": hit["_id"], "url": d.get("url"), "source": d.get("source"), "title": d.get("title"),
        "transaction": d.get("transaction"), "property_type": d.get("property_type"),
        "price": d.get("price"), "charges": d.get("charges"), "charges_included": d.get("charges_included"),
        "deposit": d.get("deposit"), "furnished": d.get("furnished"), "floor": d.get("floor"),
        "surface_m2": d.get("surface_m2"), "rooms": d.get("rooms"),
        "land_m2": d.get("land_m2"), "city": d.get("city"), "postcode": d.get("postcode"),
        "image": (d.get("images") or [None])[0], "text_source": d.get("text_source"),
        "status": d.get("status") or "new", "status_note": d.get("status_note") or "",
        "first_seen": d.get("first_seen"), "price_history": d.get("price_history") or [],
        "match": match, "matches": [{k: m.get(k) for k in ("watch", "name", "score", "verdict")} for m in matches],
        "space": {"label": space.get("label") or d.get("largest_space_label"), "m2": space.get("m2") or d.get("largest_space_m2"),
                  "kind": space.get("kind"), "length": space.get("length_m"), "width": space.get("width_m"),
                  "ceiling": space.get("ceiling_m") or (d.get("facts") or {}).get("ceiling_m")},
        "market": d.get("market"), "market_line": market_line(d.get("market")),
        "commute": d.get("commute") or [], "commute_line": commute_line(d.get("commute") or []),
        "summary": a.get("summary") or "", "pros": a.get("pros") or [], "cons": a.get("cons") or [],
        "red_flags": a.get("red_flags") or [], "questions": a.get("questions_for_agent") or [],
        "application_message": a.get("application_message") if d.get("transaction") == "rent" else None,
        "energy": prop.get("energy_class"), "condition": prop.get("condition"), "analyzed": bool(a),
    }


class Api:
    def __init__(self, cfg, es, assistant, radar):
        self.cfg, self.es, self.assistant, self.radar = cfg, es, assistant, radar

    def watches(self) -> dict:
        return {"watches": [watch_info(w) for w in self.cfg.watches if w.enabled]}

    def listings(self, params: dict) -> dict:
        watch = params.get("watch") or None
        verdicts = [v for v in params.get("verdict", "").split(",") if v]
        statuses = [s for s in params.get("status", "").split(",") if s]
        limit = max(1, min(int(params.get("limit") or 40), 200))
        filters = build_filters(verdicts=verdicts or None, statuses=statuses or None, watch=watch,
                                transaction=params.get("transaction") or None)
        query = params.get("q", "").strip()
        if query:
            hits = self.assistant.retriever.search(query, filters, size=limit, watch=watch)
        else:
            sort = params.get("sort", "score")
            order = (watch_sort(watch) if sort == "score" else [{"first_seen": "desc"}] if sort == "new"
                     else [{"price": {"order": "asc", "missing": "_last"}}])
            body = {"size": limit, "_source": {"excludes": _EXCLUDE}, "query": {"bool": {"filter": filters}}, "sort": order}
            hits = self.es.search(body).get("hits", {}).get("hits", [])
        transaction = params.get("transaction") or None
        return {"items": [card(h, watch) for h in hits], "counts": self.counts(watch, verdicts, statuses, transaction)}

    def counts(self, watch, verdicts, statuses, transaction) -> dict:
        """How many listings per status (under the verdict filter) and per verdict (under the status
        filter), for the tabs and the "show weaker matches" button. One query, size 0."""
        base = build_filters(watch=watch, transaction=transaction, include_rejected=True)
        by_verdict = build_filters(watch=watch, verdicts=verdicts, include_rejected=True) if verdicts else []
        by_status = build_filters(statuses=statuses or None)
        if watch:
            verdict_terms = {"m": {"nested": {"path": "matches"}, "aggs": {"w": {
                "filter": {"term": {"matches.watch": watch}},
                "aggs": {"v": {"terms": {"field": "matches.verdict", "size": 10}}}}}}}
        else:
            verdict_terms = {"v": {"terms": {"field": "best_verdict", "size": 10}}}
        body = {"size": 0, "query": {"bool": {"filter": base}}, "aggs": {
            "status": {"filter": {"bool": {"filter": by_verdict}}, "aggs": {"v": {"terms": {"field": "status", "size": 10}}}},
            "verdict": {"filter": {"bool": {"filter": by_status}}, "aggs": verdict_terms}}}
        try:
            aggs = self.es.search(body).get("aggregations") or {}
        except Exception:  # noqa: BLE001 - counts are a nicety, never a failure
            return {"status": {}, "verdict": {}}
        verdict_root = aggs.get("verdict", {})
        verdict_root = verdict_root.get("m", {}).get("w", {}) if watch else verdict_root
        buckets = lambda node: {b["key"]: b["doc_count"] for b in node.get("v", {}).get("buckets", [])}  # noqa: E731
        return {"status": buckets(aggs.get("status", {})), "verdict": buckets(verdict_root)}

    def listing(self, doc_id: str) -> dict | None:
        doc = self.es.get_listing(doc_id)
        if not doc:
            return None
        doc.pop("embedding", None)
        return {**card({"_id": doc_id, "_source": doc}), "description": doc.get("description") or doc.get("snippet"),
                "images": doc.get("images") or [], "analysis": doc.get("analysis")}

    def ask(self, body: dict) -> dict:
        question = (body.get("question") or "").strip()
        if not question:
            raise ValueError("Type a question first.")
        out = self.assistant.ask(question)
        return {"answer": out["answer"], "items": [card(h) for h in out["hits"]], "plan": out["plan"]}

    def set_status(self, doc_id: str, body: dict) -> dict:
        self.radar.mark(doc_id, body.get("status", ""), body.get("note", ""))
        return {"ok": True, "status": body.get("status")}

    def add(self, body: dict) -> dict:
        url = (body.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError("Paste the full link of the listing (starting with https://).")
        doc = self.radar.add_url(url, text=(body.get("text") or "").strip() or None)
        return {"item": card({"_id": f"{doc['source']}-{doc['source_id']}", "_source": doc})}


def make_handler(api: Api, token: str, index_html: str, log=print):
    class Handler(BaseHTTPRequestHandler):
        server_version = "cassiopeia"

        def log_message(self, fmt, *args):  # quiet
            pass

        def _send(self, code: int, payload: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Robots-Tag", "noindex, nofollow")  # private app; DVF terms forbid indexing
            self.end_headers()
            self.wfile.write(payload)

        def _json(self, code: int, obj) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _authorized(self) -> bool:
            sent = self.headers.get("Authorization", "")
            return not token or secrets.compare_digest(sent, f"Bearer {token}")

        def _body(self) -> dict:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 1_000_000:
                raise ValueError("Request too large.")
            return json.loads(self.rfile.read(length) or b"{}") if length else {}

        def _handle(self, method: str) -> None:
            parts = urlsplit(self.path)
            path = parts.path
            if method == "GET" and path in ("/", "/index.html"):
                return self._send(200, index_html.encode(), "text/html; charset=utf-8")
            if path == "/api/health":
                return self._json(200, {"ok": True})
            if not path.startswith("/api/"):
                return self._json(404, {"error": "Not found."})
            if not self._authorized():
                return self._json(401, {"error": "Enter the access code shown by: docker compose logs web"})
            try:
                if method == "GET" and path == "/api/watches":
                    return self._json(200, api.watches())
                if method == "GET" and path == "/api/listings":
                    return self._json(200, api.listings({k: v[0] for k, v in parse_qs(parts.query).items()}))
                if method == "GET" and (m := re.fullmatch(r"/api/listings/([^/]+)", path)):
                    item = api.listing(unquote(m.group(1)))
                    return self._json(200, item) if item else self._json(404, {"error": "This listing is not in the index."})
                if method == "POST" and path == "/api/ask":
                    return self._json(200, api.ask(self._body()))
                if method == "POST" and (m := re.fullmatch(r"/api/listings/([^/]+)/status", path)):
                    return self._json(200, api.set_status(unquote(m.group(1)), self._body()))
                if method == "POST" and path == "/api/add":
                    return self._json(200, api.add(self._body()))
                return self._json(404, {"error": "Not found."})
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            except Exception as e:  # noqa: BLE001 - report, keep serving
                log(f"web error on {method} {path}: {e!r}")
                return self._json(500, {"error": f"Cassiopeia hit an error: {e}"})

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

    return Handler


def make_server(api: Api, host: str, port: int, token: str, log=print) -> ThreadingHTTPServer:
    index_html = (STATIC / "index.html").read_text(encoding="utf-8")
    return ThreadingHTTPServer((host, port), make_handler(api, token, index_html, log))


def serve(cfg, api: Api, host: str, port: int, log=print) -> None:
    token = web_token(cfg)
    server = make_server(api, host, port, token, log)
    log(f"Cassiopeia web app: http://{host}:{port}   access code: {token}")
    server.serve_forever()

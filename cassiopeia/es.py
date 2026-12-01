"""A tiny Elasticsearch client (plain HTTP, no dependency) and the index layout.

Two indices:
- <prefix>-listings: one document per listing: facts, description, Claude's
                     profile, the checklist for each watch, market check,
                     commute times, your status, and an embedding
- <prefix>-alerts:   one percolator query per watch (and your own alerts); each
                     new listing is matched against all of them in one request."""
from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request

ANALYSIS = {
    "filter": {
        "fr_elision": {"type": "elision", "articles_case": True,
                       "articles": ["l", "m", "t", "qu", "n", "s", "j", "d", "c", "jusqu", "quoiqu", "lorsqu", "puisqu"]},
        "fr_stemmer": {"type": "stemmer", "language": "light_french"},
        "fr_synonyms": {"type": "synonym_graph", "synonyms": [
            "sejour, salon, piece de vie, piece a vivre, living",
            "sous sol, soubassement",
            "grange, hangar, dependance, remise, annexe",
            "atelier, loft, plateau",
            "hsp, hauteur sous plafond",
            "terrasse, balcon, loggia",
            "parking, garage, box, stationnement",
            "studio, t1, f1",
        ]},
    },
    "analyzer": {
        "fr_index": {"tokenizer": "standard", "filter": ["fr_elision", "lowercase", "asciifolding", "fr_stemmer"]},
        "fr_search": {"tokenizer": "standard",
                      "filter": ["fr_elision", "lowercase", "asciifolding", "fr_synonyms", "fr_stemmer"]},
    },
}
SETTINGS = {"number_of_shards": 1, "number_of_replicas": 0, "analysis": ANALYSIS}
_TEXT_FR = {"type": "text", "analyzer": "fr_index", "search_analyzer": "fr_search"}
_TEXT = {"type": "text"}
_KW, _INT, _FLOAT, _BOOL, _DATE = ({"type": t} for t in ("keyword", "integer", "float", "boolean", "date"))
_OFF = {"type": "object", "enabled": False}

LISTING_PROPERTIES = {
    "source": _KW, "source_id": _KW, "url": _KW,
    "title": _TEXT_FR, "snippet": _TEXT_FR, "description": _TEXT_FR,
    "transaction": _KW, "property_type": _KW,
    "price": {"type": "long"}, "charges": _FLOAT, "charges_included": _BOOL, "deposit": _FLOAT, "furnished": _BOOL,
    "surface_m2": _FLOAT, "land_m2": _FLOAT, "rooms": _INT, "bedrooms": _INT, "floor": _INT,
    "city": _KW, "postcode": _KW, "insee": _KW, "location": {"type": "geo_point"}, "location_precision": _KW,
    "text_source": _KW, "images": {"type": "keyword", "index": False},
    "first_seen": _DATE, "last_seen": _DATE, "status": _KW, "status_note": _TEXT, "status_at": _DATE,
    "fingerprint": _KW, "notified_alerts": _KW, "price_history": _OFF,
    "largest_space_m2": _FLOAT, "largest_space_label": _KW, "largest_space_kind": _KW,
    "facts": {"properties": {"ceiling_m": _FLOAT, "flags": _KW, "spaces": _OFF}},
    "analysis": {"properties": {
        "summary": _TEXT,
        "largest_space": {"properties": {"name": _KW, "kind": _KW, "area_m2": _FLOAT, "length_m": _FLOAT,
                                         "width_m": _FLOAT, "ceiling_m": _FLOAT, "size_source": _KW}},
        "property": {"properties": {
            "condition": _KW, "energy_class": _KW, "year_built": _INT, "bathrooms": _INT, "levels": _INT,
            "floor": _INT, "elevator": _BOOL, "furnished": _BOOL, "heating": _TEXT, "outdoor": _TEXT, "parking": _TEXT,
        }},
        "costs": {"properties": {"monthly_charges": _FLOAT, "property_tax_year": _FLOAT, "deposit": _FLOAT,
                                 "agency_fees": _TEXT}},
        "location": {"properties": {"environment": _KW, "notes": _TEXT}},
        "pros": _TEXT, "cons": _TEXT, "red_flags": _TEXT, "questions_for_agent": _TEXT_FR,
        "application_message": {"type": "text", "index": False},
        "spaces": _OFF, "evaluations": _OFF, "model": _KW, "analyzed_at": _DATE,
    }},
    "matches": {"type": "nested", "properties": {
        "watch": _KW, "score": _INT, "verdict": _KW, "met": _INT, "total": _INT, "why": _TEXT,
        "transaction": _KW, "name": _KW, "requirements": _OFF,
    }},
    "best_score": _INT, "best_verdict": _KW, "best_watch": _KW,
    "market": {"properties": {"kind": _KW, "delta_pct": _FLOAT, "median_m2": _FLOAT, "price_m2": _FLOAT,
                              "low_m2": _FLOAT, "high_m2": _FLOAT, "n": _INT, "scope": _KW, "since": _KW, "note": _TEXT}},
    "commute": {"properties": {"place": _KW, "mode": _KW, "minutes": _FLOAT, "km": _FLOAT, "approx": _BOOL}},
}
ALERT_PROPERTIES = {**LISTING_PROPERTIES, "query": {"type": "percolator"}, "alert_name": _KW, "priority": _INT}


def listing_properties(dims: int = 0) -> dict:
    if not dims:
        return LISTING_PROPERTIES
    return {**LISTING_PROPERTIES,
            "embedding": {"type": "dense_vector", "dims": dims, "index": True, "similarity": "cosine"}}


class ESError(RuntimeError):
    def __init__(self, status: int, body: str):
        super().__init__(f"Elasticsearch HTTP {status}: {body}")
        self.status = status


def _hits(data: dict) -> list[dict]:
    return data.get("hits", {}).get("hits", [])


class ES:
    def __init__(self, url="http://localhost:9200", username="", password="", api_key="",
                 prefix="cassiopeia", timeout: float = 30, opener=None, dims: int = 0):
        self.url = url.rstrip("/")
        self.listings, self.alerts = f"{prefix}-listings", f"{prefix}-alerts"
        self.dims = dims  # embedding size, 0 = no vector field
        self.timeout = timeout
        self._open = opener or urllib.request.urlopen
        self.headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if api_key:
            self.headers["Authorization"] = f"ApiKey {api_key}"
        elif username:
            self.headers["Authorization"] = "Basic " + base64.b64encode(f"{username}:{password}".encode()).decode()

    def request(self, method: str, path: str, body=None, allow=()) -> tuple[int, dict]:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url + path, data=data, method=method, headers=self.headers)
        try:
            with self._open(req, timeout=self.timeout) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            raw = e.read() or b""
            if e.code in allow:
                try:
                    return e.code, (json.loads(raw) if raw else {})
                except ValueError:
                    return e.code, {}
            raise ESError(e.code, raw[:500].decode("utf-8", "replace")) from None

    def ping(self) -> bool:
        try:
            self.request("GET", "/")
            return True
        except (ESError, OSError):
            return False

    def wait_until_ready(self, timeout_s: float = 180, sleep=time.sleep) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if self.ping():
                return
            sleep(3)
        raise RuntimeError(f"Elasticsearch is not reachable at {self.url}")

    def ensure_indices(self) -> list[str]:
        created = []
        for index, props in ((self.listings, listing_properties(self.dims)), (self.alerts, ALERT_PROPERTIES)):
            status, _ = self.request("GET", f"/{index}", allow=(404,))
            if status == 404:
                status, data = self.request("PUT", f"/{index}", allow=(400,), body={
                    "settings": SETTINGS, "mappings": {"dynamic": False, "properties": props}})
                if status == 200:
                    created.append(index)
                    continue
                if "resource_already_exists" not in json.dumps(data):  # the worker and the web app start together
                    raise ESError(status, json.dumps(data)[:500])
            self.request("PUT", f"/{index}/_mapping", {"properties": props})  # add fields from newer versions
        return created

    @staticmethod
    def _id(doc_id: str) -> str:
        return urllib.parse.quote(doc_id, safe="")

    def get_listing(self, doc_id: str) -> dict | None:
        status, data = self.request("GET", f"/{self.listings}/_doc/{self._id(doc_id)}", allow=(404,))
        return data.get("_source") if status == 200 and data.get("found") else None

    def put_listing(self, doc_id: str, doc: dict) -> None:
        self.request("PUT", f"/{self.listings}/_doc/{self._id(doc_id)}?refresh=wait_for", doc)

    def update_fields(self, doc_id: str, fields: dict) -> None:
        self.request("POST", f"/{self.listings}/_update/{self._id(doc_id)}?refresh=wait_for", {"doc": fields})

    def find_by_fingerprint(self, fingerprint: str, exclude_id: str) -> list[dict]:
        body = {"size": 10, "query": {"bool": {"filter": [{"term": {"fingerprint": fingerprint}}],
                                               "must_not": [{"ids": {"values": [exclude_id]}}]}}}
        _, data = self.request("POST", f"/{self.listings}/_search", body)
        return [{**h["_source"], "_id": h["_id"]} for h in _hits(data)]

    def search(self, body: dict) -> dict:
        return self.request("POST", f"/{self.listings}/_search", body)[1]

    def knn(self, vector: list[float], k: int, filters: list | None = None, source=None) -> dict:
        body = {"size": k, "knn": {"field": "embedding", "query_vector": vector, "k": k,
                                   "num_candidates": max(100, k * 10)}}
        if filters:
            body["knn"]["filter"] = filters
        if source is not None:
            body["_source"] = source
        return self.search(body)

    def recent_feedback(self, size: int = 8) -> list[dict]:
        """Your latest notes on listings, so Claude learns your taste."""
        body = {"size": size, "_source": ["title", "status", "status_note"],
                "query": {"bool": {"filter": [{"exists": {"field": "status_note"}}]}},
                "sort": [{"status_at": {"order": "desc", "unmapped_type": "date"}}]}
        return [{"title": h["_source"].get("title", ""), "status": h["_source"].get("status"),
                 "note": h["_source"].get("status_note")} for h in _hits(self.search(body))]

    def all_ids(self, limit: int = 1000) -> list[str]:
        body = {"size": limit, "_source": False, "query": {"match_all": {}}, "sort": [{"first_seen": "desc"}]}
        return [h["_id"] for h in _hits(self.search(body))]

    def put_alert(self, alert_id: str, name: str, query: dict, priority: int = 3) -> None:
        self.request("PUT", f"/{self.alerts}/_doc/{self._id(alert_id)}?refresh=true",
                     {"alert_name": name, "priority": priority, "query": query})

    def list_alerts(self) -> list[dict]:
        _, data = self.request("POST", f"/{self.alerts}/_search", {"size": 200, "query": {"match_all": {}}})
        return [{"id": h["_id"], **h["_source"]} for h in _hits(data)]

    def delete_alert(self, alert_id: str) -> None:
        self.request("DELETE", f"/{self.alerts}/_doc/{self._id(alert_id)}?refresh=true", allow=(404,))

    def percolate(self, doc: dict) -> list[dict]:
        """Saved alerts that this listing matches."""
        doc = {k: v for k, v in doc.items() if k != "embedding"}
        body = {"size": 100, "_source": ["alert_name", "priority"],
                "query": {"percolate": {"field": "query", "document": doc}}}
        _, data = self.request("POST", f"/{self.alerts}/_search", body)
        return [{"id": h["_id"], **h.get("_source", {})} for h in _hits(data)]

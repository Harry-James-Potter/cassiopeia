"""Test doubles: fake HTTP responses, a fake index, a fake Claude, etc."""
import copy
import io
import json
import urllib.error
from email.message import Message

from cassiopeia.config import Config, WatchCfg
from cassiopeia.fetch import FetchResult


class FakeResponse:
    def __init__(self, body, status=200, url="", content_type="text/html; charset=utf-8"):
        self._body = body if isinstance(body, bytes) else body.encode()
        self._stream = io.BytesIO(self._body)
        self.status = status
        self._url = url
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def read(self, n=-1):
        return self._stream.read() if n is None or n < 0 else self._stream.read(n)

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(url, code, body=b"{}"):
    return urllib.error.HTTPError(url, code, "error", Message(), io.BytesIO(body))


def house_watch(**kw):
    return WatchCfg(**{"id": "house", "name": "House with a big room", "transaction": "buy", "types": ["maison"],
                       "max_price": 450000, "requirements": ["A room of at least 50 m² for a table tennis table",
                                                             "A garden"], "min_score": 60, **kw})


def flat_watch(**kw):
    return WatchCfg(**{"id": "flat", "name": "Flat to rent in Nantes", "transaction": "rent", "types": ["appartement"],
                       "max_price": 1100, "postcode_prefixes": ["44"],
                       "requirements": ["A balcony", "nice: A separate office room"], "min_score": 55, **kw})


def config(*watches):
    cfg = Config()
    cfg.watches = list(watches) or [house_watch(), flat_watch()]
    return cfg


def watch_predicate(watch_id, min_score):
    return lambda d: any(m["watch"] == watch_id and m["score"] >= min_score for m in d.get("matches", []))


class FakeES:
    """In-memory stand-in; `alerts` are (id, name, priority, predicate) tuples."""

    def __init__(self, alerts=()):
        self.docs = {}
        self.alerts = list(alerts)

    def get_listing(self, doc_id):
        return copy.deepcopy(self.docs.get(doc_id))

    def put_listing(self, doc_id, doc):
        self.docs[doc_id] = json.loads(json.dumps(doc))  # must be JSON-serialisable, like the real thing

    def update_fields(self, doc_id, fields):
        self.docs[doc_id].update(copy.deepcopy(fields))

    def find_by_fingerprint(self, fp, exclude_id):
        return [{**copy.deepcopy(d), "_id": k} for k, d in self.docs.items()
                if k != exclude_id and d.get("fingerprint") == fp]

    def percolate(self, doc):
        return [{"id": a, "alert_name": n, "priority": p} for a, n, p, pred in self.alerts if pred(doc)]

    def recent_feedback(self, size=8):
        return [{"title": d.get("title"), "status": d.get("status"), "note": d["status_note"]}
                for d in self.docs.values() if d.get("status_note")][:size]

    def search(self, body):
        """Returns every listing (query ignored): enough to test the wiring."""
        hits = [{"_id": k, "_source": copy.deepcopy(d)} for k, d in self.docs.items()][: body.get("size", 10)]
        return {"hits": {"total": {"value": len(hits)}, "hits": hits}}

    def knn(self, vector, k, filters=None, source=None):
        return self.search({"size": k})

    def all_ids(self, limit=1000):
        return list(self.docs)[:limit]


def evaluation(watch_id, *statuses):
    """statuses: (status, evidence) per requirement, in order."""
    return {"watch_id": watch_id, "why": f"why {watch_id}",
            "requirements": [{"id": f"r{i}", "status": s, "evidence": e, "note": ""}
                             for i, (s, e) in enumerate(statuses, 1)]}


PROFILE = {
    "summary": "Renovated family house with a 55 m² living room and 3.1 m ceilings.",
    "largest_space": {"name": "séjour", "kind": "room", "area_m2": 55, "length_m": None, "width_m": None,
                      "ceiling_m": 3.1, "size_source": "text"},
    "spaces": [{"name": "séjour", "kind": "room", "level": "rdc", "area_m2": 55, "ceiling_m": 3.1, "notes": None}],
    "property": {"condition": "good", "year_built": None, "energy_class": "C", "heating": None, "bathrooms": None,
                 "levels": None, "floor": None, "elevator": None, "furnished": None, "outdoor": None, "parking": "garage"},
    "costs": {"monthly_charges": None, "property_tax_year": None, "deposit": None, "agency_fees": None},
    "location": {"environment": "suburb", "notes": None},
    "pros": ["55 m² living room", "3.1 m ceilings"], "cons": ["Closed kitchen"], "red_flags": [],
    "questions_for_agent": ["Quelles sont les dimensions exactes du séjour ?"],
    "application_message": "Bonjour, votre appartement m'intéresse beaucoup...",
    "evaluations": [evaluation("house", ("met", "Séjour de 55 m² très lumineux"), ("unknown", ""))],
}


class FakeLLM:
    model = "fake-haiku"

    def __init__(self, profile=PROFILE, plan=None, answer_text="Best pick: [leboncoin-3123456789]."):
        self.profile, self.plan, self.answer_text = profile, plan, answer_text
        self.calls, self.answers, self.last_error = [], [], ""

    def analyze_listing(self, title, description, basics, facts, watches=(), me_profile="", feedback=(), images=()):
        self.calls.append({"title": title, "watches": [w.id for w in watches], "feedback": list(feedback),
                           "images": list(images), "me": me_profile, "basics": basics})
        return copy.deepcopy(self.profile)

    def parse_query(self, text):
        return copy.deepcopy(self.plan)

    def answer(self, question, context, me_profile=""):
        self.answers.append(context)
        return self.answer_text


class FakeEmbedder:
    def __init__(self):
        self.calls = []

    def embed(self, texts, kind="document"):
        self.calls.append((kind, list(texts)))
        return [[float(len(t) % 7), 1.0, 0.5] for t in texts]


class FakeNotifier:
    def __init__(self):
        self.sent = []

    def send(self, title, message, url=None, priority=3, tags=(), app_url=None):
        self.sent.append({"title": title, "message": message, "url": url, "priority": priority, "app_url": app_url})
        return True


class FakeFetcher:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def get(self, url):
        self.calls.append(url)
        html = self.pages.get(url)
        if html is None:
            return FetchResult(url, url, 403, reason="HTTP 403")
        return FetchResult(url, url, 200, html)

    def resolve(self, url):
        return url, ""


class FakeGeo:
    TOWNS = {"44120": {"lat": 47.17, "lon": -1.47, "insee": "44215", "name": "Vertou"},
             "44300": {"lat": 47.25, "lon": -1.52, "insee": "44109", "name": "Nantes"},
             "44190": {"lat": 47.10, "lon": -1.28, "insee": "44043", "name": "Clisson"}}

    def town(self, postcode=None, city=None):
        return self.TOWNS.get(postcode)

    def locate(self, postcode=None, city=None):
        t = self.town(postcode, city)
        return {"lat": t["lat"], "lon": t["lon"]} if t else None

    def resolve_place(self, place):
        return self.locate(place)

"""The radar: alert email -> listing -> page text -> facts -> Claude's profile and
checklists -> market check -> commute -> embedding -> Elasticsearch -> alerts."""
from __future__ import annotations

import hashlib
import json
import re
import time
from datetime import datetime, timezone
from urllib.parse import quote

from .alerts import format_listing, fmt_price
from .embeddings import EmbeddingError, search_text
from .extract import rules
from .extract.basics import detect_transaction, parse_basics
from .extract.llm import largest_space
from .fetch import extract_page
from .matching import build_match, passes_filters
from .sources.email_alerts import Candidate, candidates_from_message
from .sources.portals import match_listing

STATUSES = ("new", "interesting", "visited", "rejected")
_BASIC_KEYS = ("price", "surface_m2", "land_m2", "rooms", "bedrooms", "city", "postcode", "property_type", "charges",
               "charges_included", "deposit", "furnished", "floor")


def utcnow() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _sha(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()


def fingerprint(doc: dict) -> str | None:
    """The same home on several portals gets the same fingerprint (deal, town, surface, price)."""
    place = doc.get("postcode") or (doc.get("city") or "").lower()
    surface, price = doc.get("surface_m2"), doc.get("price")
    if not (place and surface and price):
        return None
    step = 50.0 if doc.get("transaction") == "rent" else 10000.0
    return f"{doc.get('transaction') or '?'}|{place}|{int(round(surface / 5.0) * 5)}|{int(round(price / step))}"


class Radar:
    def __init__(self, cfg, es, notifier, fetcher=None, geo=None, llm=None, mailbox=None, extra_portals=(),
                 log=print, embedder=None, market=None, commute=None):
        self.cfg, self.es, self.notifier = cfg, es, notifier
        self.fetcher, self.geo, self.llm, self.mailbox = fetcher, geo, llm, mailbox
        self.embedder, self.market, self.commute = embedder, market, commute
        self.extra_portals = tuple(extra_portals)
        self.log = log
        self._feedback: tuple[float | None, list] = (None, [])
        self._centers: dict | None = None
        if fetcher is not None and hasattr(fetcher, "is_listing"):
            fetcher.is_listing = lambda url: match_listing(url, self.extra_portals) is not None

    def centers(self) -> dict:
        if self._centers is None:
            self._centers = {w.id: self.geo.resolve_place(w.center) if (self.geo and w.center) else None
                             for w in self.cfg.watches}
        return self._centers

    # ---- one listing -------------------------------------------------------------------------
    def process_candidate(self, cand: Candidate, override_text: str | None = None, force: bool = False) -> dict:
        doc_id = cand.id
        existing = self.es.get_listing(doc_id) or {}
        now = utcnow()
        title = cand.title or existing.get("title", "")
        snippet = cand.snippet or existing.get("snippet", "")
        description, text_source, page_title, page_basics = "", "alert", "", {}
        images = list(existing.get("images") or [])
        if existing.get("text_source") in ("page", "manual") and existing.get("description"):
            description, text_source = existing["description"], existing["text_source"]
        if override_text:
            description, text_source = override_text.strip(), "manual"
        elif not description and self.fetcher is not None:
            res = self.fetcher.get(cand.url)
            if res.ok:
                page = extract_page(res.html, res.final_url)
                if page.description:
                    description, text_source = page.description, "page"
                page_title, page_basics = page.title, page.basics
                title = title or page_title
                images = page.images or images
            else:
                self.log(f"  {doc_id}: page not readable ({res.reason}), keeping the alert text")

        transaction = detect_transaction(cand.url, f"{title}\n{description}\n{snippet}") or existing.get("transaction")
        basics = parse_basics(f"{cand.title}\n{page_title}", f"{description}\n{snippet}", transaction)
        exact_point = page_basics.pop("location", None)
        basics.update({k: v for k, v in page_basics.items() if v not in (None, "")})
        for key in _BASIC_KEYS:
            if key not in basics and existing.get(key) is not None:
                basics[key] = existing[key]

        doc = {
            "source": cand.source, "source_id": cand.source_id, "url": cand.url, "title": title,
            "snippet": snippet, "description": description, "images": images, **basics,
            "transaction": transaction, "text_source": text_source,
            "first_seen": existing.get("first_seen") or now, "last_seen": now,
            "status": existing.get("status") or "new",
            "notified_alerts": list(existing.get("notified_alerts") or []),
            "price_history": list(existing.get("price_history") or []),
        }
        for key in ("status_note", "status_at"):
            if existing.get(key):
                doc[key] = existing[key]
        self._locate(doc, existing, exact_point)

        fp = fingerprint(doc)
        if not description and fp:  # the same home may have been read on another portal
            for other in self.es.find_by_fingerprint(fp, doc_id):
                if other.get("description") and other.get("text_source") in ("page", "manual"):
                    description = doc["description"] = other["description"]
                    doc["text_source"], doc["borrowed_from"] = "borrowed", other.get("_id")
                    break

        candidates = [w for w in self.cfg.watches if passes_filters(w, doc, self.centers().get(w.id))]
        self._analyze(doc, existing, candidates, force)
        if self.market is not None:
            doc["market"] = self.market.check(doc)
        if self.commute is not None and candidates:
            doc["commute"] = self.commute.for_listing(doc)
        self._embed(doc, existing, force)
        old_price, new_price = existing.get("price"), doc.get("price")
        if new_price and new_price != old_price:
            doc["price_history"].append({"date": now, "price": new_price})
        doc["fingerprint"] = fingerprint(doc)
        self.es.put_listing(doc_id, doc)
        self._alert(doc_id, doc, old_price)
        return doc

    def _locate(self, doc: dict, existing: dict, exact_point: dict | None) -> None:
        town = self.geo.town(doc.get("postcode"), doc.get("city")) if (self.geo and (doc.get("postcode") or doc.get("city"))) else None
        if exact_point:
            doc["location"], doc["location_precision"] = exact_point, "exact"
        elif town:
            doc["location"], doc["location_precision"] = {"lat": town["lat"], "lon": town["lon"]}, "town"
        elif existing.get("location"):
            doc["location"], doc["location_precision"] = existing["location"], existing.get("location_precision", "town")
        if town and town.get("insee"):
            doc["insee"] = town["insee"]
        elif existing.get("insee"):
            doc["insee"] = existing["insee"]

    def _analyze(self, doc: dict, existing: dict, candidates: list, force: bool) -> None:
        """Rules always; Claude's profile and checklists when available."""
        description, snippet = doc["description"], doc["snippet"]
        text = description or snippet
        full_text = bool(description)
        facts = rules.facts(text, doc["title"])
        doc["facts"] = {"ceiling_m": facts["ceiling_m"], "flags": facts["flags"], "spaces": facts["spaces"]}
        llm_text = description or (snippet if len(snippet) >= 150 else "")
        profile = None
        if self.llm and llm_text and (self.cfg.llm.analyze == "all" or candidates):
            signature = json.dumps([[w.id, list(w.requirements)] for w in candidates], ensure_ascii=False)
            digest = _sha(llm_text + "|" + signature)
            if not force and existing.get("desc_hash") == digest and existing.get("analysis"):
                profile = existing["analysis"]  # same text, same watches: already analysed
            else:
                basics = {k: doc.get(k) for k in ("transaction", *_BASIC_KEYS)}
                profile = self.llm.analyze_listing(doc["title"], llm_text, basics, facts, candidates,
                                                   me_profile=self.cfg.me.profile, feedback=self.feedback(),
                                                   images=doc.get("images") or [])
                if profile:
                    profile.update(model=self.llm.model, analyzed_at=utcnow())
                else:
                    self.log(f"  {doc['source']}-{doc['source_id']}: Claude unavailable ({self.llm.last_error})")
            if profile:
                doc["desc_hash"] = digest
        elif existing.get("analysis") and not force:
            profile = existing["analysis"]
        if profile:
            doc["analysis"] = profile
            if doc.get("transaction") != "rent":
                profile["application_message"] = None
        space = largest_space(profile, facts, llm_text or text)
        doc.update(largest_space_m2=space.get("m2"), largest_space_label=space.get("label"),
                   largest_space_kind=space.get("kind"))
        doc["largest_space"] = space
        evaluations = {e.get("watch_id"): e for e in (profile or {}).get("evaluations", [])}
        doc["matches"] = [build_match(w, evaluations.get(w.id), llm_text or text, full_text) for w in candidates]
        best = max(doc["matches"], key=lambda m: m["score"], default=None)
        doc.update(best_score=best["score"] if best else 0, best_verdict=best["verdict"] if best else None,
                   best_watch=best["watch"] if best else None)

    def _embed(self, doc: dict, existing: dict, force: bool) -> None:
        if self.embedder is None:
            return
        text = search_text(doc)
        digest = _sha(text)
        if not force and existing.get("embed_hash") == digest and existing.get("embedding"):
            doc["embedding"], doc["embed_hash"] = existing["embedding"], digest
            return
        try:
            doc["embedding"] = self.embedder.embed([text], kind="document")[0]
            doc["embed_hash"] = digest
        except EmbeddingError as e:
            self.log(f"  embeddings unavailable ({e})")

    def feedback(self) -> list:
        """Your recent notes on listings (cached 10 minutes)."""
        stamp, notes = self._feedback
        if stamp is None or time.monotonic() - stamp > 600:
            try:
                notes = self.es.recent_feedback(8)
            except Exception:  # noqa: BLE001 - feedback is a nice-to-have
                notes = []
            self._feedback = (time.monotonic(), notes)
        return notes

    # ---- alerts ------------------------------------------------------------------------------
    def _alert(self, doc_id: str, doc: dict, old_price) -> None:
        matches = {m["watch"]: m for m in doc["matches"]}
        best = max(doc["matches"], key=lambda m: m["score"], default=None)
        tags = ["key"] if doc.get("transaction") == "rent" else ["house"]
        changed = False
        for alert in self.es.percolate(doc):
            alert_id = alert["id"]
            if alert_id in doc["notified_alerts"]:
                continue
            doc["notified_alerts"].append(alert_id)
            changed = True
            if self._sent_for_same_home(doc_id, doc, alert_id):
                self.log(f"  {doc_id}: matches '{alert_id}', already sent for this home on another portal")
                continue
            match = matches.get(alert_id.removeprefix("watch-")) or best
            title, message = format_listing(doc, match, alert.get("alert_name") or alert_id)
            self.notifier.send(title, message, url=doc["url"], priority=alert.get("priority", 3), tags=tags,
                               app_url=self._app_url(doc_id))
            self.log(f"  {doc_id}: ALERT {alert_id} -> {title}")
        new_price = doc.get("price")
        watch = self.cfg.watch(best["watch"]) if best else None
        if (self.cfg.alerts.price_drop and best and watch and old_price and new_price and new_price < old_price
                and best["score"] >= watch.min_score):
            rent = doc.get("transaction") == "rent"
            title, message = format_listing(doc, best, f"Price drop {fmt_price(old_price, rent)} → {fmt_price(new_price, rent)}")
            self.notifier.send(title, message, url=doc["url"], priority=4, tags=["chart_with_downwards_trend"],
                               app_url=self._app_url(doc_id))
            self.log(f"  {doc_id}: PRICE DROP {old_price} -> {new_price}")
        if changed:
            self.es.update_fields(doc_id, {"notified_alerts": doc["notified_alerts"]})

    def _app_url(self, doc_id: str) -> str | None:
        base = (self.cfg.web.public_url or "").rstrip("/")
        return f"{base}/#id={quote(doc_id)}" if base else None

    def _sent_for_same_home(self, doc_id: str, doc: dict, alert_id: str) -> bool:
        fp = doc.get("fingerprint")
        if not fp:
            return False
        return any(alert_id in (o.get("notified_alerts") or []) for o in self.es.find_by_fingerprint(fp, doc_id))

    # ---- actions -----------------------------------------------------------------------------
    def add_url(self, url: str, text: str | None = None, title: str = "") -> dict:
        """Add a listing by hand (found elsewhere, or pasted text when the page is blocked)."""
        hit = match_listing(url, self.extra_portals)
        source, canon, listing_id = hit or ("manual", url, _sha(url)[:16])
        if not title and text:  # the first sentence stands in for a title
            title = re.split(r"(?<=[^\d\s])[.!\n]", text.strip(), maxsplit=1)[0][:90].strip()
        return self.process_candidate(Candidate(canon, source, listing_id, title=title), override_text=text)

    def reanalyze(self, doc_id: str) -> dict | None:
        """Run Claude, the checks and the embeddings again (after editing your watches, say)."""
        doc = self.es.get_listing(doc_id)
        if not doc:
            return None
        cand = Candidate(doc["url"], doc["source"], doc["source_id"], doc.get("title", ""), doc.get("snippet", ""))
        text = doc.get("description") if doc.get("text_source") == "manual" else None
        return self.process_candidate(cand, override_text=text, force=True)

    def mark(self, doc_id: str, status: str, note: str = "") -> None:
        if status not in STATUSES:
            raise ValueError(f"status must be one of {', '.join(STATUSES)}")
        fields = {"status": status, "status_at": utcnow()}
        if note:
            fields["status_note"] = note.strip()
        self.es.update_fields(doc_id, fields)
        self._feedback = (None, [])  # the next analysis sees the new note

    # ---- mailbox loop ------------------------------------------------------------------------
    def poll_once(self) -> dict:
        messages = self.mailbox.fetch_new()
        resolve = self.fetcher.resolve if self.fetcher is not None else None
        seen, candidates = set(), []
        for _uid, msg in messages:
            for cand in candidates_from_message(msg, resolve=resolve, extra=self.extra_portals):
                if cand.id not in seen:
                    seen.add(cand.id)
                    candidates.append(cand)
        errors = 0
        for cand in candidates:
            try:
                self.process_candidate(cand)
            except Exception as e:  # noqa: BLE001 - one bad listing must not stop the radar
                errors += 1
                self.log(f"  {cand.id}: error {e!r}")
        self.mailbox.commit()
        return {"emails": len(messages), "listings": len(candidates), "errors": errors}

    def run_forever(self) -> None:
        self.log(f"Cassiopeia is running: checking the mailbox every {self.cfg.poll_interval_s} s")
        while True:
            try:
                stats = self.poll_once()
                if stats["emails"]:
                    self.log(f"{utcnow()} {stats}")
            except KeyboardInterrupt:
                raise
            except Exception as e:  # noqa: BLE001 - keep running, retry next round
                self.log(f"{utcnow()} poll failed: {e!r}")
            time.sleep(self.cfg.poll_interval_s)

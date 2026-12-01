"""Watches (saved searches): which listings pass their filters, and how well
each listing meets their requirements.

Claude gives a status for each requirement with a quote from the listing. Cassiopeia
then checks that the quote really is in the listing, and computes the score
itself, so the same statuses always give the same score."""
from __future__ import annotations

import re

from .extract import rules
from .geo import km_between
from .textnorm import fold, squash

STATUS_WEIGHT = {"met": 1.0, "likely": 0.7, "unknown": 0.4, "not_met": 0.0}
SYMBOL = {"met": "✓", "likely": "~", "unknown": "?", "not_met": "✗"}
_ROOM_WORDS = re.compile(r"piece|room|salle|sejour|salon|espace|space|garage|grange|barn|atelier|workshop|sous[\s-]sol|loft")
_CONVERT_WORDS = re.compile(r"garage|grange|barn|atelier|workshop|convert|transform|amenag|sous[\s-]sol|basement|dependance")
_SIZE = re.compile(r"(\d{2,4})\s?m(?:2|²)")


def requirement_items(watch) -> list[dict]:
    items = []
    for i, raw in enumerate(watch.requirements, 1):
        text = str(raw).strip()
        nice = text.lower().startswith("nice:")
        items.append({"id": f"r{i}", "text": text[5:].strip() if nice else text, "nice": nice})
    return items


def monthly_cost(doc: dict) -> float:
    """The price to compare with a budget: for rentals, charges included."""
    price = doc.get("price") or 0
    if doc.get("transaction") == "rent" and not doc.get("charges_included") and doc.get("charges"):
        price += doc["charges"]
    return price


def passes_filters(watch, doc: dict, center: dict | None = None) -> bool:
    """The filters the portals already know. Unknown values let the listing through."""
    if not watch.enabled:
        return False
    if doc.get("transaction") and doc["transaction"] != watch.transaction:
        return False
    if watch.types and doc.get("property_type") and doc["property_type"] not in watch.types:
        return False
    if watch.max_price and doc.get("price") and monthly_cost(doc) > watch.max_price * 1.03:  # a little room to negotiate
        return False
    if watch.min_surface_m2 and doc.get("surface_m2") and doc["surface_m2"] < watch.min_surface_m2:
        return False
    if watch.min_rooms and doc.get("rooms") and doc["rooms"] < watch.min_rooms:
        return False
    if watch.postcode_prefixes or (watch.radius_km and center):
        in_prefix = bool(doc.get("postcode")) and any(doc["postcode"].startswith(str(p)) for p in watch.postcode_prefixes)
        in_radius = bool(center and watch.radius_km and doc.get("location")) and \
            km_between(center, doc["location"]) <= watch.radius_km
        known = doc.get("postcode") or doc.get("location")
        if known and not (in_prefix or in_radius):
            return False
    return True


def verify_quote(evidence: str, text: str) -> bool:
    """Is the quote really in the listing? (Tolerant to accents, case and spacing.)"""
    quote, body = squash(fold(evidence or "")), squash(fold(text or ""))
    if len(quote) < 6:
        return False
    if quote[:40] in body:
        return True
    words = re.findall(r"[a-z0-9]{4,}", quote)
    return bool(words) and sum(w in body for w in words) / len(words) >= 0.8


def rules_status(requirement: str, text: str, full_text: bool) -> dict:
    """Without Claude, only room-size requirements can be checked (by the rules)."""
    low = fold(requirement)
    size = _SIZE.search(low)
    if not (size and _ROOM_WORDS.search(low)):
        return {"status": "unknown", "evidence": "", "note": "needs Claude to check"}
    need = float(size.group(1))
    feats = rules.analyze(text, min_space_m2=need, accept_convertible=bool(_CONVERT_WORDS.search(low)),
                          full_text=full_text)
    found = feats.get("best_space_m2")
    if found is None:
        return {"status": "unknown", "evidence": "", "note": "no room size in the listing"}
    status = "met" if found >= need else "not_met"
    return {"status": status, "evidence": feats.get("evidence", ""),
            "note": f"largest space found: {feats.get('best_space_label')} {found:g} m²"}


def score(statuses: list[dict]) -> tuple[int, str]:
    """0-100 from the statuses. A must-have that is not met caps the score at 40.
    Verdicts: strong (75+), possible (55+), unknown (low because half the must-haves aren't said), unlikely."""
    if not statuses:
        return 70, "possible"  # no requirements: passing the filters is the match
    weights = [0.5 if s.get("nice") else 1.0 for s in statuses]
    total = sum(w * STATUS_WEIGHT.get(s["status"], 0.4) for w, s in zip(weights, statuses)) / sum(weights)
    value = round(100 * total)
    musts = [s for s in statuses if not s.get("nice")] or statuses
    if any(s["status"] == "not_met" for s in musts):
        return min(value, 40), "unlikely"
    if value >= 75:
        return value, "strong"
    if value >= 55:
        return value, "possible"
    # Low only because the listing doesn't say: a lead to complete, not a bad match.
    if 2 * sum(s["status"] == "unknown" for s in musts) >= len(musts):
        return value, "unknown"
    return value, "unlikely"


def build_match(watch, evaluation: dict | None, text: str, full_text: bool) -> dict:
    """One watch's checklist for one listing."""
    given = {r.get("id"): r for r in (evaluation or {}).get("requirements", [])}
    statuses = []
    for item in requirement_items(watch):
        got = given.get(item["id"])
        if got:
            status = got.get("status") if got.get("status") in STATUS_WEIGHT else "unknown"
            entry = {"status": status, "evidence": got.get("evidence", ""), "note": got.get("note", "")}
            from_photo = entry["evidence"].lower().startswith("photo:")
            if status != "unknown" and not from_photo and not verify_quote(entry["evidence"], text):
                entry["status"] = {"met": "likely", "likely": "unknown", "not_met": "unknown"}[status]
                entry["note"] = (entry["note"] + "; " if entry["note"] else "") + "quote not found in the listing"
        else:
            entry = rules_status(item["text"], text, full_text)
        statuses.append({**item, **entry})
    value, verdict = score(statuses)
    return {"watch": watch.id, "name": watch.name or watch.id, "transaction": watch.transaction,
            "score": value, "verdict": verdict, "why": (evaluation or {}).get("why", ""),
            "met": sum(s["status"] == "met" for s in statuses), "total": len(statuses), "requirements": statuses}


def checklist_line(match: dict) -> str:
    parts = [f"{match['met']}/{match['total']} met"] if match["total"] else ["no requirements"]
    unknown = sum(r["status"] == "unknown" for r in match["requirements"])
    failed = sum(r["status"] == "not_met" for r in match["requirements"])
    if unknown:
        parts.append(f"{unknown} unknown")
    if failed:
        parts.append(f"{failed} not met")
    return ", ".join(parts)

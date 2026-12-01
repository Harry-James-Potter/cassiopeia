"""Alerts live in Elasticsearch as percolator queries (one per watch, plus your
own), so each new listing is checked against all of them at once. Matches are
pushed to your phone with ntfy (free app, iOS/Android) and/or Telegram."""
from __future__ import annotations

import json
import re
import urllib.request

from .commute import commute_line
from .market import market_line
from .matching import SYMBOL, checklist_line


def watch_alert_id(watch_id: str) -> str:
    return f"watch-{watch_id}"


def _nested(watch_ids: list[str], extra: list[dict]) -> dict:
    return {"nested": {"path": "matches", "query": {"bool": {"filter": [{"terms": {"matches.watch": watch_ids}}, *extra]}}}}


def build_alerts(cfg) -> list[dict]:
    alerts = []
    for w in cfg.watches:
        if not w.enabled:
            continue
        alerts.append({
            "id": watch_alert_id(w.id), "alert_name": w.name or w.id, "watch": w.id,
            "priority": 5 if w.transaction == "rent" else 4,  # rentals go in hours: loudest push
            "query": _nested([w.id], [{"range": {"matches.score": {"gte": w.min_score}}}]),
        })
    buy_ids = [w.id for w in cfg.watches if w.enabled and w.transaction == "buy"]
    if (big := cfg.alerts.unknown_min_surface_m2) and buy_ids:
        alerts.append({
            "id": "big-unread", "alert_name": f"Big house ({big:g} m²+) whose description couldn't be read",
            "priority": 2, "query": {"bool": {"filter": [
                _nested(buy_ids, [{"term": {"matches.verdict": "unknown"}}]),
                {"term": {"text_source": "alert"}}, {"range": {"surface_m2": {"gte": big}}}]}},
        })
    for i, custom in enumerate(cfg.alerts.custom):
        query = json.loads(custom["query"]) if isinstance(custom["query"], str) else custom["query"]
        name = custom.get("name") or f"custom {i + 1}"
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or str(i + 1)
        alerts.append({"id": f"custom-{slug}", "alert_name": name, "priority": int(custom.get("priority", 3)),
                       "query": query})
    return alerts


def install_alerts(es, cfg) -> list[dict]:
    """Write the alerts from config.toml and remove the ones that are gone."""
    alerts = build_alerts(cfg)
    for alert in alerts:
        es.put_alert(alert["id"], alert["alert_name"], alert["query"], alert["priority"])
    keep = {a["id"] for a in alerts}
    for old in es.list_alerts():
        if old["id"] not in keep:
            es.delete_alert(old["id"])
    return alerts


def fmt_price(value, rent: bool = False) -> str:
    return f"{int(value):,}".replace(",", " ") + (" €/month" if rent else " €")


def fmt_m2(value) -> str:
    value = float(value)
    return (f"{value:.0f}" if value.is_integer() else f"{value:.1f}".replace(".", ",")) + " m²"


def fmt_m(value) -> str:
    return f"{float(value):.2f}".rstrip("0").rstrip(".").replace(".", ",") + " m"


def describe(doc: dict) -> str:
    """'Appartement 64 m² 3 p. — Nantes (44300)'"""
    what = " ".join(x for x in (
        (doc.get("property_type") or "").capitalize(),
        fmt_m2(doc["surface_m2"]) if doc.get("surface_m2") else "",
        f"{doc['rooms']} p." if doc.get("rooms") else "",
    ) if x)
    where = doc.get("city") or ""
    if doc.get("postcode"):
        where = f"{where} ({doc['postcode']})".strip()
    return " — ".join(x for x in (what, where) if x)


def format_listing(doc: dict, match: dict | None, reason: str) -> tuple[str, str]:
    """(title, message) of a push notification."""
    rent = doc.get("transaction") == "rent"
    head = [f"{match['score']}/100" if match else "", match["name"] if match else "",
            fmt_price(doc["price"], rent) if doc.get("price") else ""]
    lines = [describe(doc)]
    if match and match["requirements"]:
        lines.append(checklist_line(match))
        lines.extend(f"{SYMBOL[r['status']]} {r['text'][:70]}" for r in match["requirements"][:5])
    if line := market_line(doc.get("market")):
        lines.append(line)
    if line := commute_line(doc.get("commute") or []):
        lines.append(line)
    summary = (doc.get("analysis") or {}).get("summary")
    if summary:
        lines.append(summary)
    if rent and (doc.get("analysis") or {}).get("application_message"):
        lines.append("Application message ready: open Cassiopeia to copy it")
    lines.append(f"{reason} · {doc.get('source', '')}")
    return " · ".join(x for x in head if x), "\n".join(x for x in lines if x)


class Notifier:
    def __init__(self, ntfy_server="https://ntfy.sh", ntfy_topic="", ntfy_token="",
                 telegram_token="", telegram_chat_id="", opener=None, log=print):
        self.ntfy_server, self.ntfy_topic, self.ntfy_token = ntfy_server.rstrip("/"), ntfy_topic, ntfy_token
        self.telegram_token, self.telegram_chat_id = telegram_token, telegram_chat_id
        self._open = opener or urllib.request.urlopen
        self.log = log

    def _post_json(self, url: str, payload: dict, headers: dict | None = None) -> None:
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                     headers={"Content-Type": "application/json", **(headers or {})})
        with self._open(req, timeout=15) as resp:
            resp.read()

    def send(self, title: str, message: str, url: str | None = None, priority: int = 3, tags=(),
             app_url: str | None = None) -> bool:
        """url: the listing on its portal. app_url: the same listing in Cassiopeia, when [web] public_url is set;
        tapping the push then opens Cassiopeia, where the checklist and the application message are."""
        delivered = False
        if self.ntfy_topic:
            payload = {"topic": self.ntfy_topic, "title": title, "message": message,
                       "priority": int(priority), "tags": list(tags)}
            actions = ([{"action": "view", "label": "Open in Cassiopeia", "url": app_url}] if app_url else []) + \
                      ([{"action": "view", "label": "Open listing", "url": url}] if url else [])
            if app_url or url:
                payload["click"] = app_url or url
                payload["actions"] = actions
            headers = {"Authorization": f"Bearer {self.ntfy_token}"} if self.ntfy_token else {}
            try:
                self._post_json(self.ntfy_server + "/", payload, headers)
                delivered = True
            except OSError as e:
                self.log(f"ntfy failed: {e}")
        if self.telegram_token and self.telegram_chat_id:
            text = f"{title}\n{message}" + (f"\n{url}" if url else "") + (f"\nIn Cassiopeia: {app_url}" if app_url else "")
            try:
                self._post_json(f"https://api.telegram.org/bot{self.telegram_token}/sendMessage",
                                {"chat_id": self.telegram_chat_id, "text": text})
                delivered = True
            except OSError as e:
                self.log(f"telegram failed: {e}")
        if not delivered:
            self.log(f"[alert] {title}\n{message}\n{url or ''}")
        return delivered

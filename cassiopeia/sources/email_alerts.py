"""Read the listing alerts that property portals email you (IMAP) and pull out
each listing link with the text of its card (title, price, town...)."""
from __future__ import annotations

import email
import imaplib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email import policy
from email.message import Message
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path

from ..textnorm import fold, squash, tidy
from .portals import find_listing_urls, looks_non_listing, match_listing

_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_BLOCK_TAGS = {"p", "div", "br", "tr", "td", "th", "li", "h1", "h2", "h3", "h4", "h5", "h6",
               "table", "section", "article"}
_SKIP_TAGS = {"script", "style", "head", "title"}
_URL = re.compile(r"https?://[^\s<>\"']+")
_FOOTER = re.compile(r"desinscri|unsubscribe|gerer mes alertes|vous recevez cet|mentions legales")


@dataclass
class Candidate:
    url: str
    source: str
    source_id: str
    title: str = ""
    snippet: str = ""
    received_at: str = ""
    via: str = ""

    @property
    def id(self) -> str:
        return f"{self.source}-{self.source_id}"


class _LinkText(HTMLParser):
    """HTML -> plain text, remembering where each link starts and its anchor text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[dict] = []
        self._len = 0
        self._skip = 0
        self._open: dict | None = None

    def _emit(self, s: str) -> None:
        self.parts.append(s)
        self._len += len(s)

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP_TAGS:
            self._skip += 1
            return
        if tag in _BLOCK_TAGS:
            self._emit("\n")
        if tag == "a":
            self._open = {"href": (dict(attrs).get("href") or "").strip(), "pos": self._len, "text": ""}
            self.links.append(self._open)

    def handle_endtag(self, tag):
        if tag in _SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
            return
        if tag == "a":
            self._open = None
        if tag in _BLOCK_TAGS:
            self._emit("\n")

    def handle_data(self, data):
        if self._skip:
            return
        self._emit(data)
        if self._open is not None:
            self._open["text"] += data


def message_bodies(msg: Message) -> tuple[str, str]:
    """(html, plain text) of an email."""
    html = text = ""
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/html", "text/plain"):
            continue
        try:
            content = part.get_content()
        except (AttributeError, LookupError, ValueError):
            payload = part.get_payload(decode=True) or b""
            content = payload.decode(part.get_content_charset() or "utf-8", "replace")
        if ctype == "text/html" and not html:
            html = content
        elif ctype == "text/plain" and not text:
            text = content
    return html, text


def _received(msg: Message) -> str:
    try:
        return parsedate_to_datetime(str(msg.get("Date"))).astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        return ""


def candidates_from_message(msg: Message, resolve=None, extra=(), max_resolve: int = 40) -> list[Candidate]:
    """Listings announced in one alert email.

    `resolve(url) -> (final_url, body)` follows tracking links; without it only
    direct listing links are found."""
    html, plain = message_bodies(msg)
    if html:
        parser = _LinkText()
        parser.feed(html)
        parser.close()
        text, links = "".join(parser.parts), parser.links
    else:
        text = plain or ""
        links = [{"href": m.group(0), "pos": m.start(), "text": ""} for m in _URL.finditer(text)]

    found: dict[str, dict] = {}
    resolved = 0
    for link in links:
        href = link["href"]
        if not href.lower().startswith(("http://", "https://")):
            continue
        hit = match_listing(href, extra)
        if hit is None and resolve is not None and resolved < max_resolve and not looks_non_listing(href, link["text"]):
            resolved += 1
            final, body = resolve(href)
            hit = match_listing(final, extra) or next(iter(find_listing_urls(body, extra)), None)
        if hit is None:
            continue
        source, url, listing_id = hit
        entry = found.setdefault(url, {"source": source, "id": listing_id, "pos": link["pos"], "title": ""})
        if not entry["title"] and squash(link["text"]):
            entry["title"] = squash(link["text"])

    ordered = sorted(found.items(), key=lambda kv: kv[1]["pos"])
    sender, received = str(msg.get("From", "")), _received(msg)
    out = []
    for i, (url, entry) in enumerate(ordered):
        last = i + 1 == len(ordered)
        end = entry["pos"] + 600 if last else ordered[i + 1][1]["pos"]
        chunk = text[entry["pos"]:end]
        if last and (footer := _FOOTER.search(fold(chunk))):
            chunk = chunk[:footer.start()]
        snippet = tidy(chunk)[:800]
        title = entry["title"] or snippet.split("\n", 1)[0][:120]
        out.append(Candidate(url, entry["source"], entry["id"], title, snippet, received, sender))
    return out


def _quote(folder: str) -> str:
    return '"' + folder.replace('"', '\\"') + '"' if " " in folder else folder


def _uidvalidity(conn) -> int:
    try:
        _, data = conn.response("UIDVALIDITY")
        if data and data[0]:
            return int(data[0])
    except (ValueError, TypeError, imaplib.IMAP4.error):
        pass
    return 0


class Mailbox:
    """New messages from an IMAP folder. Remembers the last UID it processed, so
    reading the alerts on your phone does not hide them from cassiopeia."""

    def __init__(self, host, user, password, folder="INBOX", port=993,
                 state_path="data/mailbox_state.json", first_run_days=7, imap_factory=None):
        self.host, self.user, self.password = host, user, password
        self.folder, self.port = folder, port
        self.state_path = Path(state_path)
        self.first_run_days = first_run_days
        self.imap_factory = imap_factory or imaplib.IMAP4_SSL
        self._pending: dict | None = None

    def _load(self) -> dict:
        try:
            return json.loads(self.state_path.read_text())
        except (OSError, ValueError):
            return {}

    def fetch_new(self) -> list[tuple[int, Message]]:
        state = self._load()
        conn = self.imap_factory(self.host, self.port)
        try:
            conn.login(self.user, self.password)
            status, _ = conn.select(_quote(self.folder), readonly=True)
            if status != "OK":
                raise RuntimeError(f"cannot open mailbox folder {self.folder!r}")
            uidvalidity = _uidvalidity(conn)
            last = int(state.get("last_uid", 0)) if state.get("uidvalidity") == uidvalidity else 0
            if last:
                _, data = conn.uid("SEARCH", None, f"UID {last + 1}:*")
            else:
                since = datetime.now(timezone.utc) - timedelta(days=self.first_run_days)
                _, data = conn.uid("SEARCH", None, "SINCE", f"{since.day:02d}-{_MONTHS[since.month - 1]}-{since.year}")
            uids = sorted(u for u in (int(x) for x in (data[0] or b"").split()) if u > last)
            messages = []
            for uid in uids:
                _, parts = conn.uid("FETCH", str(uid), "(BODY.PEEK[])")
                raw = next((p[1] for p in parts or [] if isinstance(p, tuple) and len(p) > 1), None)
                if raw:
                    messages.append((uid, email.message_from_bytes(raw, policy=policy.default)))
            self._pending = {"uidvalidity": uidvalidity, "last_uid": uids[-1] if uids else last}
            return messages
        finally:
            try:
                conn.logout()
            except Exception:  # noqa: BLE001 - closing is best effort
                pass

    def commit(self) -> None:
        """Call after processing what fetch_new() returned."""
        if self._pending is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self._pending))
        self._pending = None

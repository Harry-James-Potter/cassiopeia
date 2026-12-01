"""Open listing pages politely and pull out the description.

cassiopeia only opens the listings your alerts point to, one at a time, with a
pause in between. If a site answers with an anti-bot challenge, cassiopeia does
not try to get around it: the listing keeps the alert text and is flagged."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from html import unescape
from html.parser import HTMLParser

from .textnorm import tidy

DEFAULT_UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36 cassiopeia/0.5.1")
_CHALLENGE_SMALL_PAGE = ("datadome", "px-captcha", "perimeterx", "cf-chl-", "challenge-platform",
                         "please enable js and disable any ad blocker", "attention required! | cloudflare",
                         "<title>just a moment...</title>")


def is_challenge(html: str) -> bool:
    head = html[:30000].lower()
    if "captcha-delivery.com" in head:
        return True
    # Normal pages may load anti-bot scripts too; a challenge page is small.
    return len(html) < 15000 and any(marker in head for marker in _CHALLENGE_SMALL_PAGE)


class _StopAtListing(urllib.request.HTTPRedirectHandler):
    """Follow a tracking link's redirects, but stop as soon as one points to a
    listing: we learn the listing URL without loading the portal page."""

    def __init__(self, is_listing):
        super().__init__()
        self.is_listing = is_listing
        self.found: str | None = None

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if self.is_listing(newurl):
            self.found = newurl
            return None  # urllib then raises HTTPError(3xx), caught by resolve()
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int
    html: str = ""
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.status == 200 and bool(self.html) and not self.reason


class Fetcher:
    def __init__(self, user_agent: str = "", min_delay_s: float = 15.0, timeout_s: float = 20.0,
                 opener=None, sleep=time.sleep, clock=time.monotonic, is_listing=None):
        self.user_agent = user_agent or DEFAULT_UA
        self.min_delay_s, self.timeout_s = min_delay_s, timeout_s
        self._injected = opener
        self._open = opener or urllib.request.urlopen
        self._sleep, self._clock = sleep, clock
        self._last: float | None = None
        self._resolved: dict[str, tuple[str, str]] = {}
        self.is_listing = is_listing or (lambda url: False)

    def _wait(self, min_delay: float | None = None) -> None:
        if self._last is not None:
            delay = (self.min_delay_s if min_delay is None else min_delay) - (self._clock() - self._last)
            if delay > 0:
                self._sleep(delay)
        self._last = self._clock()

    def _request(self, url: str) -> urllib.request.Request:
        return urllib.request.Request(url, headers={
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.5",
        })

    def get(self, url: str) -> FetchResult:
        self._wait()
        try:
            with self._open(self._request(url), timeout=self.timeout_s) as resp:
                raw = resp.read(4_000_000)
                html = raw.decode(resp.headers.get_content_charset() or "utf-8", "replace")
                status, final = getattr(resp, "status", 200), resp.geturl() or url
        except urllib.error.HTTPError as e:
            return FetchResult(url, e.geturl() or url, e.code, reason=f"HTTP {e.code}")
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return FetchResult(url, url, 0, reason=f"network error: {e}")
        if is_challenge(html):
            return FetchResult(url, final, status, reason="anti-bot challenge")
        return FetchResult(url, final, status, html)

    def resolve(self, url: str) -> tuple[str, str]:
        """Follow a tracking link: (final URL, start of the body)."""
        if url in self._resolved:
            return self._resolved[url]
        self._wait(1.0)  # trackers, not the portals: a short pause is enough
        stopper = _StopAtListing(self.is_listing)
        open_ = self._injected or urllib.request.build_opener(stopper).open
        final, body = url, ""
        try:
            with open_(self._request(url), timeout=self.timeout_s) as resp:
                final = resp.geturl() or url
                body = resp.read(80_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            final = stopper.found or e.geturl() or url
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        self._resolved[url] = (final, body)
        return final, body


@dataclass
class PageData:
    title: str = ""
    description: str = ""
    basics: dict = field(default_factory=dict)
    images: list = field(default_factory=list)


def _image_urls(value) -> list[str]:
    """schema.org 'image': a URL, an ImageObject, or a list of either."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [u for u in (value.get("contentUrl") or value.get("url"),) if isinstance(u, str)]
    if isinstance(value, list):
        return [u for item in value for u in _image_urls(item)]
    return []


_LD = re.compile(r"<script[^>]+type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", re.S | re.I)
_JSON_TEXT = re.compile(r"\"(?:description|body|descriptif|longDescription|texte|text)\"\s*:\s*"
                        r"\"((?:[^\"\\]|\\.){120,40000}?)\"")
_META = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR = re.compile(r"([a-zA-Z:_-]+)\s*=\s*(\"[^\"]*\"|'[^']*')")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_TAGS = re.compile(r"<[^>]+>")
_SKIP_TYPES = {"Organization", "BreadcrumbList", "ListItem", "WebSite", "WebPage", "Person", "Brand",
               "ImageObject", "RealEstateAgent", "Place", "PostalAddress"}


def _clean(s: str) -> str:
    return tidy(unescape(_TAGS.sub(" ", s or "")))


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from _walk(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk(value)


def _num(value):
    if isinstance(value, dict):
        value = value.get("value")
    try:
        return float(str(value).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None


def _from_jsonld(html: str) -> tuple[str, str, dict]:
    desc, title, basics = "", "", {}
    for block in _LD.findall(html):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        for node in _walk(data):
            kind = node.get("@type")
            kind = kind[0] if isinstance(kind, list) and kind else kind
            if "image" in node and kind not in ("Organization", "Brand", "RealEstateAgent", "Person"):
                basics.setdefault("images", []).extend(_image_urls(node["image"]))
            text = node.get("description")
            if isinstance(text, str) and len(text) > len(desc):
                desc = text
            if not title and isinstance(node.get("name"), str) and kind not in _SKIP_TYPES:
                title = node["name"]
            if "floorSize" in node and (surface := _num(node["floorSize"])):
                basics.setdefault("surface_m2", surface)
            if "numberOfRooms" in node and (rooms := _num(node["numberOfRooms"])):
                basics.setdefault("rooms", int(rooms))
            if "price" in node and (price := _num(node["price"])) and 15_000 <= price <= 30_000_000:
                basics.setdefault("price", int(price))
            if isinstance(node.get("postalCode"), str):
                basics.setdefault("postcode", node["postalCode"].strip())
            if isinstance(node.get("addressLocality"), str):
                basics.setdefault("city", node["addressLocality"].strip())
            lat, lon = _num(node.get("latitude")), _num(node.get("longitude"))
            if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
                basics.setdefault("location", {"lat": lat, "lon": lon})
    return _clean(desc), _clean(title), basics


def _from_embedded_json(html: str) -> str:
    """Longest description-like string in the page's embedded JSON (Next.js & co)."""
    best = ""
    for m in _JSON_TEXT.finditer(html):
        try:
            text = json.loads('"' + m.group(1) + '"')
        except ValueError:
            continue
        if len(text) > len(best):
            best = text
    return _clean(best)


def _metas(html: str) -> dict:
    out = {}
    for tag in _META.findall(html[:300_000]):
        attrs = {k.lower(): v[1:-1] for k, v in _ATTR.findall(tag)}
        key = attrs.get("property") or attrs.get("name")
        if key in ("og:title", "og:description", "description", "og:image") and "content" in attrs:
            out.setdefault(key, unescape(attrs["content"]))
    return out


class _Visible(HTMLParser):
    _SKIP = {"script", "style", "noscript", "svg", "template", "iframe", "nav", "footer", "header"}
    _BLOCK = {"p", "div", "br", "li", "tr", "td", "h1", "h2", "h3", "h4", "section", "article", "ul", "ol"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self._SKIP:
            self._skip += 1
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self._SKIP:
            self._skip = max(0, self._skip - 1)
        elif tag in self._BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def _visible_text(html: str, limit: int = 6000) -> str:
    """Last resort: page text from the <h1> on (before 'similar listings' blocks)."""
    start = html.lower().find("<h1")
    parser = _Visible()
    parser.feed(html[start:] if start >= 0 else html)
    parser.close()
    return tidy("".join(parser.parts))[:limit]


def extract_page(html: str, url: str = "") -> PageData:
    ld_desc, ld_title, basics = _from_jsonld(html)
    metas = _metas(html)
    candidates = [ld_desc, _from_embedded_json(html), metas.get("og:description", ""), metas.get("description", "")]
    description = max(candidates, key=len)
    if len(description) < 120:
        visible = _visible_text(html)
        if len(visible) >= 200:
            description = visible
    title_tag = _TITLE.search(html)
    title = ld_title or _clean(metas.get("og:title", "")) or (_clean(title_tag.group(1)) if title_tag else "")
    images = []
    for img in [*basics.pop("images", []), metas.get("og:image", "")]:
        if img.startswith(("http://", "https://")) and img not in images:
            images.append(img)
    return PageData(title=title, description=description, basics=basics, images=images[:12])

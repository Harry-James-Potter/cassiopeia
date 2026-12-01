"""Known property portals and what their listing URLs look like.

If a portal changes its URLs, or to follow a local agency, add a pattern in
config.toml under [[portals]]. Links on a known portal that look like a listing
(a long number in an 'annonce'/'detail' path) are accepted even without a pattern."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from html import unescape
from urllib.parse import urlsplit, urlunsplit


@dataclass(frozen=True)
class Portal:
    name: str
    hosts: tuple[str, ...]
    pattern: re.Pattern


def _p(name: str, hosts: list[str], pattern: str) -> Portal:
    return Portal(name, tuple(hosts), re.compile(pattern, re.I))


PORTALS = (
    _p("leboncoin", ["leboncoin.fr"], r"leboncoin\.fr/(?:ad/)?(?:ventes_immobilieres|locations)/(\d+)"),
    _p("seloger", ["seloger.com"], r"seloger\.com/annonces/[^?#]*?(\d{6,})\.htm"),
    _p("bienici", ["bienici.com"], r"bienici\.com/annonce/(?:vente|location)/(?:[^/?#]+/)+([^/?#]+)"),
    _p("pap", ["pap.fr"], r"pap\.fr/annonces/[a-z0-9-]+-r(\d{5,})"),
    _p("logic-immo", ["logic-immo.com"], r"logic-immo\.com/detail-(?:vente|location)-([0-9a-z-]{6,})\.htm"),
    _p("figaro-immo", ["immobilier.lefigaro.fr"], r"immobilier\.lefigaro\.fr/annonces/annonce-(\d+)\.html"),
    _p("notaires", ["immobilier.notaires.fr"], r"immobilier\.notaires\.fr/fr/annonce-immo-[^?#]*?(\d{5,})"),
    _p("green-acres", ["green-acres.fr", "green-acres.com"], r"green-acres\.(?:fr|com)/[^?#]*?(\d{5,})[^/?#]*\.htm"),
    _p("ouestfrance-immo", ["ouestfrance-immo.com"], r"ouestfrance-immo\.com/immobilier/(?:vente|location)/[^?#]*?(\d{6,})\.htm"),
    _p("avendrealouer", ["avendrealouer.fr"], r"avendrealouer\.fr/(?:vente|location)/[^?#]*?(\d{6,})\.html"),
    _p("paruvendu", ["paruvendu.fr"], r"paruvendu\.fr/immobilier/(?:vente|location)/[^?#]*?(\d{6,})"),
    _p("superimmo", ["superimmo.com"], r"superimmo\.com/annonces/[^?#]*?(\d{5,})"),
)

_GENERIC = re.compile(r"/(?:annonces?|detail|ad|properties|vente|achat|biens?|offre)[/_-][^?#]*?\d{5,}", re.I)
_NON_LISTING = re.compile(
    r"unsubscribe|d[ée]sinscri|d[ée]sabonn|preferences|mon-?compte|/compte|/account|/alertes?(?:[/?#]|$)|"
    r"/recherche|/search|/list(?:e|ing)?(?:[/?#]|$)|mentions-legales|/cgu|confidentialit|privacy|/aide|/help|"
    r"apps\.apple|play\.google|facebook\.|instagram\.|twitter\.|//x\.com/|linkedin\.|youtube\.|tiktok\.|"
    r"pinterest\.|^mailto:|\.(?:png|jpe?g|gif|webp|svg)(?:[?#]|$)",
    re.I,
)
_ANCHOR_NON_LISTING = re.compile(r"d[ée]sinscri|unsubscribe|d[ée]sabonn|g[ée]rer mes alertes", re.I)
_URL = re.compile(r"https?://[^\s\"'<>()\\]+")


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _on(host: str, hosts: tuple[str, ...]) -> bool:
    return any(host == h or host.endswith("." + h) for h in hosts)


def canonical(url: str) -> str:
    """Drop tracking parameters and fragments."""
    s = urlsplit(url)
    return urlunsplit((s.scheme or "https", s.netloc.lower(), s.path.rstrip("/") or "/", "", ""))


def _short_hash(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def match_listing(url: str, extra: tuple[Portal, ...] = ()) -> tuple[str, str, str] | None:
    """(portal, canonical_url, listing_id) when `url` is a listing page, else None."""
    host = host_of(url)
    if not host:
        return None
    for portal in (*extra, *PORTALS):
        if not _on(host, portal.hosts):
            continue
        m = portal.pattern.search(url)
        if m:
            canon = canonical(url)
            listing_id = m.group(1) if portal.pattern.groups and m.group(1) else _short_hash(canon)
            return portal.name, canon, listing_id
        if _GENERIC.search(urlsplit(url).path) and not _NON_LISTING.search(url):
            canon = canonical(url)
            return portal.name, canon, _short_hash(canon)
        return None
    return None


def looks_non_listing(url: str, anchor_text: str = "") -> bool:
    return bool(_NON_LISTING.search(url) or _ANCHOR_NON_LISTING.search(anchor_text or ""))


def find_listing_urls(text: str, extra: tuple[Portal, ...] = ()) -> list[tuple[str, str, str]]:
    """Listing links inside a page or email body (handles JSON-escaped slashes)."""
    out, seen = [], set()
    for url in _URL.findall(unescape(text or "").replace("\\/", "/")):
        hit = match_listing(url, extra)
        if hit and hit[1] not in seen:
            seen.add(hit[1])
            out.append(hit)
    return out


def portals_from_config(entries: list[dict] | None) -> tuple[Portal, ...]:
    portals = []
    for entry in entries or []:
        hosts = entry.get("hosts") or [entry["host"]]
        portals.append(Portal(entry["name"], tuple(hosts), re.compile(entry["pattern"], re.I)))
    return tuple(portals)

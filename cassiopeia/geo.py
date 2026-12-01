"""Town or postcode -> coordinates and INSEE code, with the French government's
free API Géo (geo.api.gouv.fr). Results are cached on disk."""
from __future__ import annotations

import json
import math
import urllib.parse
import urllib.request
from pathlib import Path

from .textnorm import fold

API = "https://geo.api.gouv.fr/communes"


def km_between(a: dict, b: dict) -> float:
    """Great-circle distance between two {"lat", "lon"} points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


class Geo:
    def __init__(self, cache_path, opener=None, timeout: float = 10):
        self.cache_path = Path(cache_path)
        self._open = opener or urllib.request.urlopen
        self.timeout = timeout
        try:
            self.cache = json.loads(self.cache_path.read_text())
        except (OSError, ValueError):
            self.cache = {}

    def _get(self, params: dict):
        req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "cassiopeia/0.5.1"})
        with self._open(req, timeout=self.timeout) as resp:
            return json.loads(resp.read())

    def town(self, postcode: str | None = None, city: str | None = None) -> dict | None:
        """{"lat", "lon", "insee", "name"} of the town centre."""
        key = f"{postcode or ''}|{fold(city or '').strip()}"
        if key in self.cache:
            return self.cache[key]
        fields_ = "nom,code,centre"
        try:
            if postcode:
                rows = self._get({"codePostal": postcode, "fields": fields_, "format": "json"})
                if city:  # a postcode can cover several towns: prefer the named one
                    want = fold(city).replace("-", " ").strip()
                    rows = sorted(rows, key=lambda r: fold(r.get("nom", "")).replace("-", " ") != want)
            elif city:
                rows = self._get({"nom": city, "fields": fields_, "boost": "population", "limit": 1, "format": "json"})
            else:
                return None
        except (OSError, ValueError):
            return None  # network trouble: don't cache, try again next time
        found = None
        for row in rows:
            coords = (row.get("centre") or {}).get("coordinates")
            if coords:
                found = {"lat": coords[1], "lon": coords[0], "insee": row.get("code"), "name": row.get("nom")}
                break
        self.cache[key] = found
        self._save()
        return found

    def locate(self, postcode: str | None = None, city: str | None = None) -> dict | None:
        town = self.town(postcode, city)
        return {"lat": town["lat"], "lon": town["lon"]} if town else None

    def resolve_place(self, place: str) -> dict | None:
        place = (place or "").strip()
        if not place:
            return None
        if place.isdigit() and len(place) == 5:
            return self.locate(postcode=place)
        return self.locate(city=place)

    def _save(self) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache))
        except OSError:
            pass

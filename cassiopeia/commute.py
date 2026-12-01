"""Travel times from each listing to the places you care about, with the IGN
Géoplateforme (free): geocoding for your addresses, route calculation for car
and walking times. Cached on disk.

Portals rarely publish the exact address, so the start point is often the
town centre: those times are marked approximate."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from pathlib import Path

GEOCODE_URL = "https://data.geopf.fr/geocodage/search"
ROUTE_URL = "https://data.geopf.fr/navigation/itineraire"
PROFILES = {"car": "car", "walk": "pedestrian"}
_TO_MINUTES = {"minute": 1, "second": 1 / 60, "hour": 60}
_TO_KM = {"kilometer": 1, "meter": 0.001}


class Commute:
    def __init__(self, places, cache_path, opener=None, log=print, timeout: float = 15):
        self.places = list(places)
        self.cache_path = Path(cache_path)
        self._open = opener or urllib.request.urlopen
        self.log, self.timeout = log, timeout
        try:
            self.cache = json.loads(self.cache_path.read_text())
        except (OSError, ValueError):
            self.cache = {}

    def _get(self, url: str, params: dict) -> dict:
        req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "cassiopeia/0.5.1"})
        with self._open(req, timeout=self.timeout) as resp:
            return json.loads(resp.read())

    def _save(self) -> None:
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache))
        except OSError:
            pass

    def place_point(self, place) -> dict | None:
        key = f"geo|{place.address}"
        if key not in self.cache:
            try:
                data = self._get(GEOCODE_URL, {"q": place.address, "limit": 1})
            except (OSError, ValueError) as e:
                self.log(f"could not geocode {place.address!r}: {e}")
                return None
            features = data.get("features") or []
            coords = features[0]["geometry"]["coordinates"] if features else None
            self.cache[key] = {"lat": coords[1], "lon": coords[0]} if coords else None
            self._save()
        return self.cache[key]

    def route(self, start: dict, end: dict, mode: str) -> dict | None:
        profile = PROFILES.get(mode)
        if not profile:
            return None
        key = f"route|{start['lat']:.3f},{start['lon']:.3f}|{end['lat']:.4f},{end['lon']:.4f}|{mode}"
        if key not in self.cache:
            params = {"resource": "bdtopo-osrm", "profile": profile, "optimization": "fastest",
                      "start": f"{start['lon']},{start['lat']}", "end": f"{end['lon']},{end['lat']}",
                      "timeUnit": "minute", "distanceUnit": "kilometer", "getSteps": "false", "getBbox": "false"}
            try:
                data = self._get(ROUTE_URL, params)
            except (OSError, ValueError) as e:
                self.log(f"route calculation failed: {e}")
                return None  # not cached: retried next time
            minutes = (data.get("duration") or 0) * _TO_MINUTES.get(data.get("timeUnit", "minute"), 1)
            km = (data.get("distance") or 0) * _TO_KM.get(data.get("distanceUnit", "kilometer"), 1)
            self.cache[key] = {"minutes": round(minutes), "km": round(km, 1)} if minutes else None
            self._save()
        return self.cache[key]

    def for_listing(self, doc: dict) -> list[dict]:
        start = doc.get("location")
        if not start or not self.places:
            return []
        approx = doc.get("location_precision") != "exact"
        out = []
        for place in self.places:
            end = self.place_point(place)
            if not end:
                continue
            for mode in place.modes:
                if trip := self.route(start, end, mode):
                    out.append({"place": place.name, "mode": mode, **trip, "approx": approx})
        return out


MAX_WALK_MIN = 60  # longer walks are kept in the data but not worth showing


def shown(trips: list[dict]) -> list[dict]:
    return [t for t in trips if not (t.get("mode") == "walk" and t.get("minutes", 0) > MAX_WALK_MIN)]


def commute_line(trips: list[dict]) -> str:
    words = {"car": "by car", "walk": "on foot"}
    return ", ".join(f"{t['place']} {'~' if t.get('approx') else ''}{t['minutes']} min {words.get(t['mode'], t['mode'])}"
                     for t in shown(trips))

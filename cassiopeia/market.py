"""Is the price right?

Purchases: median price per m² of comparable past sales nearby, from DVF (every
property sale in France, published by the tax office, with coordinates),
synced into a local SQLite file with `cassiopeia market sync`.
Rentals: the government's rent map ("carte des loyers"): advertised rents per m²,
charges included, for each town."""
from __future__ import annotations

import csv
import gzip
import io
import json
import math
import sqlite3
import statistics
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from .geo import km_between
from .textnorm import fold

SCHEMA = """
CREATE TABLE IF NOT EXISTS sales (id TEXT PRIMARY KEY, date TEXT, insee TEXT, postcode TEXT, type TEXT,
    price REAL, surface REAL, rooms INTEGER, lat REAL, lon REAL);
CREATE INDEX IF NOT EXISTS sales_town ON sales (type, insee, date);
CREATE INDEX IF NOT EXISTS sales_geo ON sales (type, lat, lon);
CREATE TABLE IF NOT EXISTS rents (insee TEXT, kind TEXT, m2 REAL, low REAL, high REAL, nobs INTEGER,
    PRIMARY KEY (insee, kind));
"""
DATA_GOUV_API = "https://www.data.gouv.fr/api/1/datasets"


def _num(value):
    try:
        return float(str(value).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def sales_from_rows(rows) -> list[tuple]:
    """DVF rows -> clean sales: exactly one house or flat per sale, plausible price per m²."""
    by_id: dict[str, list] = {}
    for row in rows:
        by_id.setdefault(row.get("id_mutation") or "", []).append(row)
    out = []
    for mutation, group in by_id.items():
        first = group[0]
        if not mutation or first.get("nature_mutation") != "Vente":
            continue
        homes = {(r.get("type_local"), r.get("surface_reelle_bati"), r.get("nombre_pieces_principales"))
                 for r in group if r.get("type_local") in ("Maison", "Appartement")}
        if len(homes) != 1:  # several homes, or none, in one sale: no clean price per m²
            continue
        kind, surface, rooms = next(iter(homes))
        price, surface = _num(first.get("valeur_fonciere")), _num(surface)
        if not price or not surface or surface < 9 or not 200 <= price / surface <= 30000:
            continue
        home = next(r for r in group if r.get("type_local") == kind)
        out.append((mutation, first.get("date_mutation"), first.get("code_commune"), first.get("code_postal"), kind,
                    price, surface, int(_num(rooms) or 0), _num(home.get("latitude")), _num(home.get("longitude"))))
    return out


def market_line(m: dict | None) -> str:
    """'8% under the median price per m² of 41 sales in town' and the like."""
    if not m:
        return ""
    delta = m["delta_pct"]
    gap = "in line with" if abs(delta) < 3 else f"{abs(delta):.0f}% {'under' if delta < 0 else 'above'}"
    if m["kind"] == "rent":
        return f"Rent {gap} the usual rent per m² in town ({m['median_m2']:g} €/m², charges included)"
    return f"Price {gap} the median of {m['n']} sales {'in town' if m['scope'] == 'town' else m['scope']} ({m['median_m2']:,} €/m²)".replace(",", " ")


class Market:
    def __init__(self, db_path, opener=None, log=print):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.db_path, check_same_thread=False)
        self.db.executescript(SCHEMA)
        self._open = opener or urllib.request.urlopen
        self.log = log

    # ---- loading -----------------------------------------------------------------------------
    def load_dvf(self, stream) -> int:
        sales = sales_from_rows(csv.DictReader(stream))
        self.db.executemany("INSERT OR REPLACE INTO sales VALUES (?,?,?,?,?,?,?,?,?,?)", sales)
        self.db.commit()
        return len(sales)

    def sync_dvf(self, departements, years, base_url: str) -> int:
        total = 0
        for year in years:
            for dep in departements:
                url = f"{base_url.rstrip('/')}/{year}/departements/{dep}.csv.gz"
                req = urllib.request.Request(url, headers={"User-Agent": "cassiopeia/0.5.1"})
                try:
                    with self._open(req, timeout=600) as resp:
                        count = self.load_dvf(io.TextIOWrapper(gzip.GzipFile(fileobj=resp), encoding="utf-8", newline=""))
                except urllib.error.HTTPError as e:
                    self.log(f"DVF {year} {dep}: HTTP {e.code} for {url}")
                    continue
                self.log(f"DVF {year}, département {dep}: {count} sales")
                total += count
        return total

    def load_rents(self, text: str, kind: str) -> int:
        sample = text[:5000]
        reader = csv.DictReader(io.StringIO(text), delimiter=";" if sample.count(";") > sample.count(",") else ",")
        cols = {fold(c).strip().lower(): c for c in reader.fieldnames or []}

        def col(*names):
            return next((cols[n] for n in names if n in cols), None)

        c_insee, c_m2 = col("insee_c", "insee", "code_insee", "codgeo"), col("loypredm2", "loyer_m2")
        c_low, c_high, c_n = col("lwr.ipm2"), col("upr.ipm2"), col("nbobs_com")
        if not (c_insee and c_m2):
            raise ValueError(f"unexpected columns in the rent map: {reader.fieldnames}")
        rows = []
        for r in reader:
            m2 = _num(r.get(c_m2))
            if r.get(c_insee) and m2:
                rows.append((r[c_insee].strip().zfill(5), kind, m2, _num(r.get(c_low)) if c_low else None,
                             _num(r.get(c_high)) if c_high else None, int(_num(r.get(c_n)) or 0) if c_n else 0))
        self.db.executemany("INSERT OR REPLACE INTO rents VALUES (?,?,?,?,?,?)", rows)
        self.db.commit()
        return len(rows)

    def _get(self, url: str) -> bytes:
        with self._open(urllib.request.Request(url, headers={"User-Agent": "cassiopeia/0.5.1"}), timeout=300) as resp:
            return resp.read()

    def sync_rent_map(self, dataset_id: str) -> int:
        meta = json.loads(self._get(f"{DATA_GOUV_API}/{dataset_id}/"))
        total = 0
        for res in meta.get("resources", []):
            name = fold(f"{res.get('title', '')} {res.get('url', '')}")
            if (res.get("format") or "").lower() != "csv" and ".csv" not in name:
                continue
            kind = ("maison" if "mai" in name else "app12" if ("app12" in name or "t1" in name)
                    else "app3" if ("app3" in name or "t3" in name) else "app")
            raw = self._get(res["url"])
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("cp1252")
            count = self.load_rents(text, kind)
            self.log(f"rent map ({kind}): {count} towns")
            total += count
        return total

    # ---- checking ----------------------------------------------------------------------------
    def check(self, doc: dict) -> dict | None:
        surface, price, ptype = doc.get("surface_m2"), doc.get("price"), doc.get("property_type")
        kind = "Maison" if ptype == "maison" else "Appartement" if ptype in ("appartement", "loft") else None
        if not (surface and price and kind):
            return None
        if doc.get("transaction") == "rent":
            return self._rent(doc, kind, surface, price)
        if doc.get("transaction") == "buy" or price > 15000:
            return self._sale(doc, kind, surface, price)
        return None

    def _sale(self, doc, kind, surface, price):
        latest = self.db.execute("SELECT MAX(date) FROM sales").fetchone()[0]
        if not latest:
            return None
        end = date.fromisoformat(latest[:10])
        since = end.replace(year=end.year - 3).isoformat()
        values, scope = [], "town"
        if doc.get("insee"):
            values = [p / s for p, s in self.db.execute(
                "SELECT price, surface FROM sales WHERE type=? AND insee=? AND date>=?", (kind, doc["insee"], since))]
        if len(values) < 8 and doc.get("location"):
            point = doc["location"]
            dlat, dlon = 0.046, 0.046 / max(0.2, math.cos(math.radians(point["lat"])))
            rows = self.db.execute(
                "SELECT price, surface, lat, lon FROM sales WHERE type=? AND date>=? AND lat BETWEEN ? AND ? "
                "AND lon BETWEEN ? AND ?", (kind, since, point["lat"] - dlat, point["lat"] + dlat,
                                             point["lon"] - dlon, point["lon"] + dlon))
            values = [p / s for p, s, la, lo in rows if la is not None and km_between(point, {"lat": la, "lon": lo}) <= 5]
            scope = "within 5 km"
        if len(values) < 5:
            return None
        q1, median, q3 = statistics.quantiles(values, n=4)
        price_m2 = price / surface
        return {"kind": "sale", "price_m2": round(price_m2), "median_m2": round(median), "low_m2": round(q1),
                "high_m2": round(q3), "delta_pct": round((price_m2 / median - 1) * 100, 1), "n": len(values),
                "scope": scope, "since": since[:7]}

    def _rent(self, doc, kind, surface, rent):
        if not doc.get("insee"):
            return None
        rooms = doc.get("rooms") or 0
        kinds = ["maison"] if kind == "Maison" else (["app12", "app"] if 0 < rooms <= 2 else ["app3", "app"] if rooms else ["app"])
        row = None
        for k in kinds:
            row = self.db.execute("SELECT m2, low, high, nobs FROM rents WHERE insee=? AND kind=?",
                                  (doc["insee"], k)).fetchone()
            if row:
                break
        if not row:
            return None
        m2, low, high, nobs = row
        note = ""
        if not doc.get("charges_included"):
            if doc.get("charges"):
                rent += doc["charges"]
            elif doc.get("charges_included") is False:
                note = "the rent excludes charges, the reference includes them"
        rent_m2 = rent / surface
        return {"kind": "rent", "price_m2": round(rent_m2, 1), "median_m2": round(m2, 1), "low_m2": low,
                "high_m2": high, "delta_pct": round((rent_m2 / m2 - 1) * 100, 1), "n": nobs, "scope": "town",
                "note": note}

import csv
import gzip
import io
import json
import tempfile
import unittest
from pathlib import Path

from cassiopeia.market import Market, market_line, sales_from_rows
from tests.helpers import FakeResponse

COLUMNS = ["id_mutation", "date_mutation", "nature_mutation", "valeur_fonciere", "code_postal", "code_commune",
           "type_local", "surface_reelle_bati", "nombre_pieces_principales", "longitude", "latitude"]


def row(mid, price, kind="Maison", surface=100, nature="Vente", date="2025-03-01", insee="44215", lat=47.17, lon=-1.47):
    return dict(zip(COLUMNS, [mid, date, nature, str(price), "44120", insee, kind, str(surface), "5", str(lon), str(lat)]))


def dvf_csv(rows) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


RENTS = ("id_zone;INSEE_C;LIBGEO;EPCI;DEP;REG;loypredm2;lwr.IPm2;upr.IPm2;TYPPRED;nbobs_com;nbobs_mail;R2_adj\n"
         "1;44109;Nantes;244400404;44;52;14,2;11,1;18,3;commune;5821;5821;0,71\n")


class Sales(unittest.TestCase):
    def test_clean_sales_only(self):
        rows = [row("a", 300000),
                {**row("a", 300000), "type_local": "Dépendance", "surface_reelle_bati": ""},  # garage of the same sale
                row("b", 500000), row("b", 500000, kind="Appartement", surface=40),           # two homes, one price
                row("c", 200000, nature="Echange"),
                row("d", 900, surface=100)]                                                   # 9 €/m²: a typo
        sales = sales_from_rows(rows)
        self.assertEqual([s[0] for s in sales], ["a"])
        self.assertEqual(sales[0][4:7], ("Maison", 300000.0, 100.0))


class Check(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.market = Market(Path(self.tmp.name) / "m.sqlite", log=lambda *_: None)

    def tearDown(self):
        self.market.db.close()
        self.tmp.cleanup()

    def test_sale_against_town_median(self):
        prices = [280000, 300000, 310000, 320000, 330000, 340000, 350000, 360000, 300000, 290000]
        self.assertEqual(self.market.load_dvf(io.StringIO(dvf_csv([row(f"m{i}", p) for i, p in enumerate(prices)]))), 10)
        doc = {"transaction": "buy", "property_type": "maison", "price": 290000, "surface_m2": 100, "insee": "44215"}
        m = self.market.check(doc)
        self.assertEqual((m["kind"], m["n"], m["scope"], m["median_m2"]), ("sale", 10, "town", 3150))
        self.assertLess(m["delta_pct"], -7)
        self.assertTrue(market_line(m).startswith("Price 8% under the median of 10 sales in town"))

    def test_sale_falls_back_to_5_km(self):
        rows = [row(f"n{i}", 300000 + i * 1000, insee="44999", lat=47.18, lon=-1.46) for i in range(6)]
        self.market.load_dvf(io.StringIO(dvf_csv(rows)))
        doc = {"transaction": "buy", "property_type": "maison", "price": 330000, "surface_m2": 100, "insee": "44215",
               "location": {"lat": 47.17, "lon": -1.47}}
        self.assertEqual(self.market.check(doc)["scope"], "within 5 km")
        self.assertIsNone(self.market.check({**doc, "location": {"lat": 48.1, "lon": -1.7}}))  # too few nearby

    def test_rent_against_rent_map(self):
        self.assertEqual(self.market.load_rents(RENTS, "app12"), 1)
        doc = {"transaction": "rent", "property_type": "appartement", "price": 640, "surface_m2": 40, "rooms": 2,
               "insee": "44109", "charges_included": True}
        m = self.market.check(doc)
        self.assertEqual((m["kind"], m["median_m2"], m["price_m2"]), ("rent", 14.2, 16.0))
        self.assertTrue(market_line(m).startswith("Rent 13% above the usual rent per m² in town"))
        hc = self.market.check({**doc, "charges_included": False, "price": 600, "charges": 40})
        self.assertEqual(hc["price_m2"], 16.0)  # charges added back

    def test_downloads(self):
        gz = gzip.compress(dvf_csv([row("x1", 250000), row("x2", 260000)]).encode())
        meta = {"resources": [{"title": "Indicateurs loyers appartements T1-T2", "format": "csv",
                               "url": "https://static.example/pred-app12-mef-dhup.csv"},
                              {"title": "Notice", "format": "pdf", "url": "https://static.example/notice.pdf"}]}
        seen = []

        def opener(req, timeout):
            seen.append(req.full_url)
            if req.full_url.endswith(".csv.gz"):
                return FakeResponse(gz)
            if "api/1/datasets" in req.full_url:
                return FakeResponse(json.dumps(meta))
            return FakeResponse(RENTS.encode("cp1252"))

        market = Market(Path(self.tmp.name) / "d.sqlite", opener=opener, log=lambda *_: None)
        self.assertEqual(market.sync_dvf(["44"], [2025], "https://files.data.gouv.fr/geo-dvf/latest/csv"), 2)
        self.assertEqual(seen[0], "https://files.data.gouv.fr/geo-dvf/latest/csv/2025/departements/44.csv.gz")
        self.assertEqual(market.sync_rent_map("693aa2feed1bf4da603faa49"), 1)
        self.assertEqual(market.db.execute("SELECT kind FROM rents").fetchone()[0], "app12")
        market.db.close()


if __name__ == "__main__":
    unittest.main()

import json
import unittest

from cassiopeia.alerts import Notifier, build_alerts, format_listing
from cassiopeia.matching import build_match
from cassiopeia.search import build_query, parse_nl_query
from tests.helpers import config, evaluation, flat_watch, house_watch


class Alerts(unittest.TestCase):
    def test_one_alert_per_watch(self):
        cfg = config(house_watch(), flat_watch(), house_watch(id="off", enabled=False))
        cfg.alerts.custom = [{"name": "Cheap big flats", "query": json.dumps({"range": {"surface_m2": {"gte": 80}}})}]
        alerts = {a["id"]: a for a in build_alerts(cfg)}
        self.assertEqual(list(alerts), ["watch-house", "watch-flat", "big-unread", "custom-cheap-big-flats"])
        self.assertEqual((alerts["watch-house"]["priority"], alerts["watch-flat"]["priority"]), (4, 5))
        nested = alerts["watch-flat"]["query"]["nested"]
        self.assertEqual(nested["path"], "matches")
        self.assertIn({"range": {"matches.score": {"gte": 55}}}, nested["query"]["bool"]["filter"])
        self.assertIn('"house"', json.dumps(alerts["big-unread"]["query"]))  # only purchase watches
        self.assertNotIn('"flat"', json.dumps(alerts["big-unread"]["query"]))

    def test_rental_notification(self):
        text = "Grand balcon exposé sud. Loyer 950 € CC."
        match = build_match(flat_watch(), evaluation("flat", ("met", "Grand balcon exposé sud"), ("unknown", "")), text, True)
        doc = {"source": "seloger", "transaction": "rent", "price": 950, "surface_m2": 45, "rooms": 2,
               "property_type": "appartement", "city": "Nantes", "postcode": "44300",
               "market": {"kind": "rent", "delta_pct": -6, "median_m2": 20.3, "n": 900, "scope": "town"},
               "commute": [{"place": "Work", "mode": "walk", "minutes": 12, "approx": False}],
               "analysis": {"summary": "Bright two-room flat.", "application_message": "Bonjour..."}}
        title, message = format_listing(doc, match, "Flat to rent in Nantes")
        self.assertEqual(title, "80/100 · Flat to rent in Nantes · 950 €/month")
        for line in ("Appartement 45 m² 2 p. — Nantes (44300)", "1/2 met, 1 unknown", "✓ A balcony",
                     "? A separate office room", "Rent 6% under the usual rent per m²", "Work 12 min on foot",
                     "Application message ready"):
            self.assertIn(line, message)

    def test_ntfy_payload(self):
        sent = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"{}"

        def opener(req, timeout):
            sent.append((req.full_url, json.loads(req.data)))
            return Resp()

        notifier = Notifier(ntfy_topic="cassiopeia-test", opener=opener)
        notifier.send("t", "m", url="https://x.example", priority=5, tags=["key"])
        url, payload = sent[0]
        self.assertEqual(url, "https://ntfy.sh/")
        self.assertEqual((payload["topic"], payload["priority"], payload["tags"]), ("cassiopeia-test", 5, ["key"]))
        self.assertEqual((payload["click"], [a["label"] for a in payload["actions"]]), ("https://x.example", ["Open listing"]))
        notifier.send("t", "m", url="https://x.example", app_url="http://nas.local:8080/#id=pap-1")
        payload = sent[1][1]
        self.assertEqual(payload["click"], "http://nas.local:8080/#id=pap-1")
        self.assertEqual([a["label"] for a in payload["actions"]], ["Open in Cassiopeia", "Open listing"])


class Search(unittest.TestCase):
    def test_natural_language(self):
        q = parse_nl_query("Grande pièce 60 m2 max 400k 30 km autour de Nantes")
        self.assertEqual((q["min_space_m2"], q["max_price"], q["near"], q["radius_km"]), (60, 400000, "nantes", 30))
        self.assertEqual(q["keywords"], "grande piece")
        rent = parse_nl_query("louer appartement balcon max 1100")
        self.assertEqual((rent["transaction"], rent["max_price"], rent["keywords"]), ("rent", 1100, "appartement balcon"))
        self.assertIsNone(parse_nl_query("grange à convertir max 80 m2 près de Clisson")["max_price"])

    def test_query_body_for_one_watch(self):
        body = build_query(watch="flat", verdicts=["strong"], transaction="rent", max_price=1100)
        filters = json.dumps(body["query"]["bool"]["filter"])
        self.assertIn('"nested"', filters)
        self.assertIn('"matches.watch": "flat"', filters)
        self.assertIn('"transaction": "rent"', filters)
        self.assertEqual(body["sort"][0]["matches.score"]["nested"]["filter"], {"term": {"matches.watch": "flat"}})
        self.assertIn("function_score", build_query(keywords="balcon")["query"])


if __name__ == "__main__":
    unittest.main()

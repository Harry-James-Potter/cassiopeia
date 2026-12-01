import unittest

from cassiopeia.matching import build_match, checklist_line, passes_filters, rules_status, score, verify_quote
from tests.helpers import evaluation, flat_watch, house_watch

TEXT = "Belle maison familiale. Séjour de 55 m² très lumineux, hauteur sous plafond 3,10 m. Cuisine fermée."


class Filters(unittest.TestCase):
    def test_transaction_type_price_and_unknowns(self):
        w = house_watch()
        self.assertTrue(passes_filters(w, {"transaction": "buy", "property_type": "maison", "price": 455000}))  # +3% ok
        self.assertFalse(passes_filters(w, {"transaction": "buy", "property_type": "maison", "price": 480000}))
        self.assertFalse(passes_filters(w, {"transaction": "rent", "property_type": "maison"}))
        self.assertFalse(passes_filters(w, {"transaction": "buy", "property_type": "appartement"}))
        self.assertTrue(passes_filters(w, {}))  # nothing known yet: let it through
        self.assertFalse(passes_filters(house_watch(enabled=False), {}))
        rent = {"transaction": "rent", "property_type": "appartement", "postcode": "44100"}
        self.assertTrue(passes_filters(flat_watch(), {**rent, "price": 1050, "charges_included": True}))
        self.assertFalse(passes_filters(flat_watch(), {**rent, "price": 1050, "charges": 100}))  # 1 150 € a month

    def test_area_by_postcode_or_radius(self):
        w = flat_watch()
        self.assertTrue(passes_filters(w, {"postcode": "44300"}))
        self.assertFalse(passes_filters(w, {"postcode": "35000"}))
        r = flat_watch(postcode_prefixes=[], radius_km=10)
        nantes, vertou, rennes = {"lat": 47.218, "lon": -1.553}, {"lat": 47.17, "lon": -1.47}, {"lat": 48.11, "lon": -1.68}
        self.assertTrue(passes_filters(r, {"location": vertou}, center=nantes))
        self.assertFalse(passes_filters(r, {"location": rennes}, center=nantes))


class Requirements(unittest.TestCase):
    def test_quotes(self):
        self.assertTrue(verify_quote("Séjour de 55 m²  très lumineux", TEXT))
        self.assertTrue(verify_quote("sejour de 55 m2 tres lumineux", TEXT))
        self.assertFalse(verify_quote("grand jardin arboré", TEXT))
        self.assertFalse(verify_quote("", TEXT))

    def test_rules_check_room_sizes_only(self):
        self.assertEqual(rules_status("A room of at least 50 m² for a table tennis table", TEXT, True)["status"], "met")
        self.assertEqual(rules_status("Une pièce de 60 m² minimum", TEXT, True)["status"], "not_met")
        self.assertEqual(rules_status("A garden", TEXT, True)["status"], "unknown")
        barn = rules_status("A 100 m² barn to convert", "Grange attenante de 150 m² au sol.", True)
        self.assertEqual(barn["status"], "met")

    def test_score(self):
        self.assertEqual(score([{"status": "met"}, {"status": "unknown"}]), (70, "possible"))
        self.assertEqual(score([{"status": "met"}, {"status": "not_met"}]), (40, "unlikely"))  # must-have missed
        self.assertEqual(score([{"status": "met"}, {"status": "not_met", "nice": True}])[0], 67)
        self.assertEqual(score([{"status": "unknown"}])[1], "unknown")
        # one must-have met, three not said: a lead to complete, not a bad match
        lead = [{"status": "met"}] + [{"status": "unknown"}] * 3 + [{"status": "unknown", "nice": True}]
        self.assertEqual(score(lead), (53, "unknown"))
        self.assertEqual(score([{"status": "likely"}, {"status": "likely"}, {"status": "unknown"}])[1], "possible")
        weak = [{"status": "likely"}, {"status": "met"}, {"status": "unknown"}, {"status": "not_met", "nice": True}]
        self.assertEqual(score(weak)[1], "possible")
        self.assertEqual(score([{"status": "met"}, {"status": "met"}]), (100, "strong"))
        self.assertEqual(score([]), (70, "possible"))

    def test_build_match_checks_the_quotes(self):
        ev = evaluation("house", ("met", "Séjour de 55 m² très lumineux"), ("met", "grand jardin arboré"))
        m = build_match(house_watch(), ev, TEXT, True)
        self.assertEqual([r["status"] for r in m["requirements"]], ["met", "likely"])
        self.assertIn("quote not found", m["requirements"][1]["note"])
        self.assertEqual((m["score"], m["met"], m["total"]), (85, 1, 2))
        photo = build_match(house_watch(), evaluation("house", ("met", "x"), ("met", "photo: lawn behind the house")), TEXT, True)
        self.assertEqual(photo["requirements"][1]["status"], "met")

    def test_without_claude(self):
        m = build_match(house_watch(), None, TEXT, True)
        self.assertEqual([r["status"] for r in m["requirements"]], ["met", "unknown"])
        self.assertEqual(checklist_line(m), "1/2 met, 1 unknown")


if __name__ == "__main__":
    unittest.main()

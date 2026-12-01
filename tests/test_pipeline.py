import copy
import json
import unittest

from cassiopeia.pipeline import Radar
from cassiopeia.sources.email_alerts import Candidate
from tests.helpers import (PROFILE, FakeEmbedder, FakeES, FakeFetcher, FakeGeo, FakeLLM, FakeNotifier, config,
                           evaluation, flat_watch, house_watch, watch_predicate)

LBC = "https://www.leboncoin.fr/ad/ventes_immobilieres/3123456789"
SLG = "https://www.seloger.com/annonces/achat/maison/vertou-44/234567890.htm"
RENT = "https://www.seloger.com/annonces/locations/appartement/nantes-44/987654321.htm"


def page(description, name="Maison 6 pièces", **extra):
    ld = {"@type": "SingleFamilyResidence", "name": name, "description": description, **extra}
    return f'<html><head><script type="application/ld+json">{json.dumps(ld)}</script></head><body><h1>x</h1></body></html>'


HOUSE_PAGE = page("Belle maison familiale. Séjour de 55 m² très lumineux, hauteur sous plafond 3,10 m. "
                  "Cuisine fermée, quatre chambres, garage.", image=["https://img.example/1.jpg"])
FLAT_PAGE = page("Appartement T2 de 45 m² au 3e étage avec ascenseur, grand balcon exposé sud. Loyer 950 € charges "
                 "comprises. Dépôt de garantie : 900 €. Disponible le 1er janvier.", name="Appartement 2 pièces 45 m²")


def lbc(price="389 000 €"):
    return Candidate(LBC, "leboncoin", "3123456789", "Maison 6 pièces 160 m²", f"Maison 6 pièces 160 m²\n{price}\nVertou 44120")


def flat():
    return Candidate(RENT, "seloger", "987654321", "Appartement 2 pièces 45 m²", "Appartement 2 pièces 45 m²\n950 € CC\nNantes (44300)")


class FakeMarket:
    def check(self, doc):
        if doc.get("transaction") == "rent":
            return {"kind": "rent", "delta_pct": 4.0, "median_m2": 20.3, "price_m2": 21.1, "n": 900, "scope": "town"}
        return {"kind": "sale", "delta_pct": -8.0, "median_m2": 2650, "price_m2": 2431, "n": 41, "scope": "town"}


class FakeCommute:
    def for_listing(self, doc):
        return [{"place": "Work", "mode": "car", "minutes": 18, "km": 12.3, "approx": True}]


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.cfg = config(house_watch(), flat_watch())
        self.cfg.me.profile = "Engineer, CDI, moving to Nantes in January, Visale guarantor."
        self.es = FakeES([("watch-house", "House with a big room", 4, watch_predicate("house", 60)),
                          ("watch-flat", "Flat to rent in Nantes", 5, watch_predicate("flat", 55))])
        self.notifier, self.llm, self.emb = FakeNotifier(), FakeLLM(), FakeEmbedder()
        self.fetcher = FakeFetcher({LBC: HOUSE_PAGE, RENT: FLAT_PAGE})
        self.logs = []
        self.radar = self.make()

    def make(self, **kw):
        args = dict(fetcher=self.fetcher, geo=FakeGeo(), llm=self.llm, embedder=self.emb, market=FakeMarket(),
                    commute=FakeCommute(), log=self.logs.append)
        args.update(kw)
        return Radar(self.cfg, self.es, self.notifier, **args)

    def test_purchase(self):
        doc = self.radar.process_candidate(lbc())
        self.assertEqual((doc["transaction"], doc["price"], doc["insee"], doc["location_precision"]),
                         ("buy", 389000, "44215", "town"))
        self.assertEqual(self.llm.calls[0]["watches"], ["house"])  # the rental watch never sees a sale
        self.assertEqual(self.llm.calls[0]["images"], ["https://img.example/1.jpg"])
        self.assertEqual([(m["watch"], m["score"], m["verdict"]) for m in doc["matches"]], [("house", 70, "possible")])
        self.assertEqual(doc["largest_space_m2"], 55)
        self.assertIsNone(doc["analysis"]["application_message"])  # only for rentals
        self.assertEqual(len(doc["embedding"]), 3)
        push = self.notifier.sent[0]
        self.assertEqual(push["title"], "70/100 · House with a big room · 389 000 €")
        self.assertEqual(push["priority"], 4)
        for text in ("1/2 met, 1 unknown", "✓ A room of at least 50 m²", "? A garden", "Price 8% under the median",
                     "Work ~18 min by car"):
            self.assertIn(text, push["message"])

        self.radar.process_candidate(lbc())  # same listing in the next alert email
        self.assertEqual((len(self.notifier.sent), len(self.llm.calls), len(self.fetcher.calls)), (1, 1, 1))

        doc = self.radar.process_candidate(lbc("369 000 €"))
        self.assertIn("Price drop 389 000 € → 369 000 €", self.notifier.sent[1]["message"])
        self.assertEqual([p["price"] for p in doc["price_history"]], [389000, 369000])

    def test_rental(self):
        profile = copy.deepcopy(PROFILE)
        profile["evaluations"] = [evaluation("flat", ("met", "grand balcon exposé sud"), ("unknown", ""))]
        self.llm.profile = profile
        doc = self.radar.process_candidate(flat())
        self.assertEqual((doc["transaction"], doc["price"], doc["charges_included"], doc["deposit"], doc["floor"]),
                         ("rent", 950, True, 900, 3))
        self.assertEqual(self.llm.calls[0]["watches"], ["flat"])
        self.assertEqual(self.llm.calls[0]["me"], self.cfg.me.profile)
        self.assertEqual((doc["matches"][0]["score"], doc["matches"][0]["verdict"]), (80, "strong"))
        push = self.notifier.sent[0]
        self.assertEqual((push["title"], push["priority"]), ("80/100 · Flat to rent in Nantes · 950 €/month", 5))
        self.assertIn("Application message ready", push["message"])
        self.assertTrue(doc["analysis"]["application_message"].startswith("Bonjour"))

    def test_push_opens_the_listing_in_cassiopeia(self):
        self.cfg.web.public_url = "http://nas.local:8080/"
        self.radar.process_candidate(lbc())
        push = self.notifier.sent[0]
        self.assertEqual((push["app_url"], push["url"]), ("http://nas.local:8080/#id=leboncoin-3123456789", LBC))

    def test_same_home_on_another_portal(self):
        self.radar.process_candidate(lbc())
        doc = self.radar.process_candidate(Candidate(SLG, "seloger", "234567890", "Maison - 6 pièces - 160 m²",
                                                     "Maison - 6 pièces - 160 m²\n389 000 €\nVertou (44120)"))
        self.assertEqual(doc["text_source"], "borrowed")
        self.assertIn("watch-house", doc["notified_alerts"])
        self.assertEqual(len(self.notifier.sent), 1)

    def test_without_claude_the_rules_check_room_sizes(self):
        doc = self.make(llm=None, embedder=None).process_candidate(lbc())
        statuses = [r["status"] for r in doc["matches"][0]["requirements"]]
        self.assertEqual(statuses, ["met", "unknown"])
        self.assertEqual(len(self.notifier.sent), 1)

    def test_filters_save_claude_calls(self):
        doc = self.radar.process_candidate(lbc("620 000 €"))  # above the house watch's budget
        self.assertEqual((doc["matches"], self.llm.calls, self.notifier.sent), ([], [], []))

    def test_feedback_reaches_the_next_analysis(self):
        self.radar.process_candidate(lbc())
        self.radar.mark("leboncoin-3123456789", "rejected", "too close to the motorway")
        self.assertEqual(self.es.docs["leboncoin-3123456789"]["status"], "rejected")
        self.radar.process_candidate(flat())
        self.assertEqual(self.llm.calls[-1]["feedback"][0]["note"], "too close to the motorway")
        with self.assertRaises(ValueError):
            self.radar.mark("leboncoin-3123456789", "maybe")

    def test_blocked_page_keeps_alert_text(self):
        doc = self.make(llm=None).process_candidate(
            Candidate(SLG, "seloger", "234567890", "Maison 7 pièces 180 m²",
                      "Maison 7 pièces 180 m²\n420 000 €\nVertou (44120)\nGrand sous-sol complet de 100 m²."))
        self.assertEqual(doc["text_source"], "alert")
        self.assertEqual(doc["largest_space_m2"], 100)
        self.assertTrue(any("page not readable" in line for line in self.logs))

    def test_reanalyze_and_manual_text(self):
        self.radar.process_candidate(lbc())
        self.radar.reanalyze("leboncoin-3123456789")
        self.assertEqual(len(self.llm.calls), 2)
        doc = self.radar.add_url("https://www.pap.fr/annonces/maison-clisson-44190-r432100999",
                                 text="Longère avec grange attenante de 150 m². Prix : 395 000 €. Clisson (44190).")
        self.assertEqual((doc["source"], doc["text_source"], doc["insee"]), ("pap", "manual", "44043"))


if __name__ == "__main__":
    unittest.main()

import json
import unittest

from cassiopeia.fetch import Fetcher, extract_page, is_challenge
from tests.helpers import FakeResponse, http_error

LONG_BODY = ("Rare sur le secteur ! Maison de 1975 entièrement rénovée. Au rez-de-chaussée, un séjour de 58 m² "
             "traversant avec 3 m de hauteur sous plafond, une cuisine fermée. À l'étage, quatre chambres. "
             "Sous-sol complet. Terrain de 900 m².")
PAGE = f"""<!doctype html><html><head><title>Maison 6 pièces 170 m² | Exemple</title>
<meta property="og:title" content="Maison 6 pièces 170 m²">
<meta name="description" content="Maison rénovée, beau séjour.">
<script type="application/ld+json">{json.dumps({
    "@context": "https://schema.org", "@type": "SingleFamilyResidence", "name": "Maison 6 pièces",
    "description": "Maison rénovée avec un beau séjour.", "floorSize": {"value": 170, "unitCode": "MTK"},
    "numberOfRooms": 6, "address": {"@type": "PostalAddress", "postalCode": "44120", "addressLocality": "Vertou"},
    "offers": {"@type": "Offer", "price": "429000"}, "geo": {"latitude": 47.17, "longitude": -1.47}})}</script>
<script id="__NEXT_DATA__" type="application/json">{json.dumps({"props": {"ad": {"body": LONG_BODY}}})}</script>
</head><body><h1>Maison</h1><p>Annonces similaires : séjour de 90 m²</p></body></html>"""


class PageExtraction(unittest.TestCase):
    def test_prefers_the_longest_description(self):
        page = extract_page(PAGE)
        self.assertEqual(page.description, LONG_BODY)
        self.assertEqual(page.title, "Maison 6 pièces")
        self.assertEqual(page.basics["surface_m2"], 170)
        self.assertEqual(page.basics["price"], 429000)
        self.assertEqual(page.basics["postcode"], "44120")
        self.assertEqual(page.basics["location"], {"lat": 47.17, "lon": -1.47})
        self.assertEqual(page.images, [])

    def test_images_from_jsonld_and_og(self):
        html = ('<meta property="og:image" content="https://img.example/cover.jpg">'
                '<script type="application/ld+json">{"@type": "House", "description": "x", "image": '
                '["https://img.example/1.jpg", {"@type": "ImageObject", "contentUrl": "https://img.example/plan.jpg"}]}'
                '</script>')
        self.assertEqual(extract_page(html).images, ["https://img.example/1.jpg", "https://img.example/plan.jpg",
                                                     "https://img.example/cover.jpg"])

    def test_visible_text_fallback(self):
        html = "<html><body><nav>Menu</nav><h1>Longère</h1><p>" + "Belle longère avec grange de 140 m². " * 8 + "</p></body></html>"
        page = extract_page(html)
        self.assertIn("grange de 140 m²", page.description)
        self.assertNotIn("Menu", page.description)

    def test_challenge_detection(self):
        self.assertTrue(is_challenge('<html><iframe src="https://geo.captcha-delivery.com/captcha/?x"></iframe></html>'))
        self.assertTrue(is_challenge("<html><title>Just a moment...</title></html>"))
        self.assertFalse(is_challenge(PAGE + "<script src='https://js.datadome.co/tags.js'></script>" + " " * 20000))


class TrackingLinks(unittest.TestCase):
    def test_redirect_stops_at_the_listing(self):
        import urllib.request

        from cassiopeia.fetch import _StopAtListing
        from cassiopeia.sources.portals import match_listing

        stopper = _StopAtListing(lambda u: match_listing(u) is not None)
        req = urllib.request.Request("https://click.tracker.example/c/1")
        listing = "https://www.leboncoin.fr/ad/ventes_immobilieres/3123456789"
        self.assertIsNone(stopper.redirect_request(req, None, 302, "Found", {}, listing))
        self.assertEqual(stopper.found, listing)
        hop = stopper.redirect_request(req, None, 302, "Found", {}, "https://tracker2.example/x")
        self.assertEqual(hop.full_url, "https://tracker2.example/x")

    def test_title_repeated_in_text_is_listed_once(self):
        from cassiopeia.extract.rules import analyze

        f = analyze("Loft 180 m²\nLoft 180 m², 4 m sous plafond", "Loft 180 m²")
        self.assertEqual(len(f["spaces"]), 1)


class PoliteFetcher(unittest.TestCase):
    def test_statuses_and_delay(self):
        slept = []
        clock = iter([0.0, 1.0, 15.0, 16.0, 30.0])  # each next fetch comes 1 s after the previous one
        responses = {
            "https://ok.example/a": FakeResponse(PAGE, url="https://ok.example/a"),
            "https://blocked.example/b": http_error("https://blocked.example/b", 403),
            "https://captcha.example/c": FakeResponse('<iframe src="https://geo.captcha-delivery.com/x">', url="c"),
        }

        def opener(req, timeout):
            r = responses[req.full_url]
            if isinstance(r, Exception):
                raise r
            return r

        f = Fetcher(min_delay_s=15, opener=opener, sleep=slept.append, clock=lambda: next(clock))
        self.assertTrue(f.get("https://ok.example/a").ok)
        blocked = f.get("https://blocked.example/b")
        self.assertEqual((blocked.ok, blocked.reason), (False, "HTTP 403"))
        self.assertEqual(f.get("https://captcha.example/c").reason, "anti-bot challenge")
        self.assertEqual(slept, [14.0, 14.0])


if __name__ == "__main__":
    unittest.main()

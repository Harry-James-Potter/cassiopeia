import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from cassiopeia.config import Config
from cassiopeia.pipeline import Radar
from cassiopeia.rag import Assistant
from cassiopeia.web import Api, card, make_server, web_token
from tests.helpers import FakeEmbedder, FakeES, FakeGeo, FakeLLM, FakeNotifier, config, house_watch

URL = "https://www.pap.fr/annonces/maison-vertou-44120-r432100123"
NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class WebApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = config(house_watch(fit_object={"name": "table tennis table", "length_m": 2.74, "width_m": 1.525,
                                             "area_length_m": 9, "area_width_m": 5.5}))
        cfg.data_dir = self.tmp.name
        self.es = FakeES()
        radar = Radar(cfg, self.es, FakeNotifier(), geo=FakeGeo(), llm=FakeLLM(), embedder=FakeEmbedder(),
                      log=lambda *_: None)
        radar.add_url(URL, text="Maison 6 pièces 160 m² à Vertou (44120). Séjour de 55 m² très lumineux, "
                                "hauteur sous plafond 3,10 m. Prix : 389 000 €.")
        assistant = Assistant(cfg, self.es, llm=FakeLLM(answer_text="Go see [pap-432100123] first."),
                              embedder=FakeEmbedder(), log=lambda *_: None)
        self.server = make_server(Api(cfg, self.es, assistant, radar), "127.0.0.1", 0, "s3cret", log=lambda *_: None)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def call(self, method, path, body=None, token="s3cret"):
        req = urllib.request.Request(self.base + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with NO_PROXY.open(req, timeout=5) as resp:
                raw = resp.read()
                return resp.status, (json.loads(raw) if resp.headers.get_content_type() == "application/json" else raw)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_page_and_auth(self):
        status, html = self.call("GET", "/", token="")
        self.assertEqual(status, 200)
        self.assertIn(b"Cassiopeia", html)
        self.assertEqual(self.call("GET", "/api/listings", token="wrong")[0], 401)

    def test_watches_and_cards(self):
        status, body = self.call("GET", "/api/watches")
        self.assertEqual(body["watches"][0]["id"], "house")
        self.assertEqual(body["watches"][0]["requirements"][1]["text"], "A garden")
        self.assertEqual(body["watches"][0]["fit_object"]["length_m"], 2.74)
        status, body = self.call("GET", "/api/listings?watch=house&sort=score")
        item = body["items"][0]
        self.assertEqual((item["id"], item["match"]["watch"], item["match"]["score"]), ("pap-432100123", "house", 70))
        self.assertEqual([r["status"] for r in item["match"]["requirements"]], ["met", "unknown"])
        self.assertEqual((item["space"]["m2"], item["energy"]), (55, "C"))
        self.assertIsNone(item["application_message"])  # a sale
        status, detail = self.call("GET", "/api/listings/pap-432100123")
        self.assertIn("Séjour de 55 m²", detail["description"])
        self.assertEqual(detail["images"], [])
        self.assertNotIn("embedding", json.dumps(detail))
        self.assertEqual(self.call("GET", "/api/listings/nope")[0], 404)

    def test_ask_status_and_add(self):
        status, body = self.call("POST", "/api/ask", {"question": "Which house should I visit first?"})
        self.assertEqual((status, body["answer"]), (200, "Go see [pap-432100123] first."))
        self.assertEqual(self.call("POST", "/api/ask", {"question": " "})[0], 400)
        status, _ = self.call("POST", "/api/listings/pap-432100123/status", {"status": "rejected", "note": "too dark"})
        self.assertEqual((status, self.es.docs["pap-432100123"]["status_note"]), (200, "too dark"))
        self.assertEqual(self.call("POST", "/api/listings/pap-432100123/status", {"status": "maybe"})[0], 400)
        status, body = self.call("POST", "/api/add", {"url": "not a link"})
        self.assertEqual(status, 400)
        self.assertIn("full link", body["error"])

    def test_counts_for_tabs(self):
        status, body = self.call("GET", "/api/listings?watch=house")
        self.assertEqual(body["counts"], {"status": {}, "verdict": {}})  # the fake index has no aggregations

        class AggES(FakeES):
            def __init__(self):
                super().__init__()
                self.bodies = []

            def search(self, body):
                self.bodies.append(body)
                if body.get("size") == 0:
                    return {"hits": {"hits": []}, "aggregations": {
                        "status": {"v": {"buckets": [{"key": "new", "doc_count": 3}, {"key": "interesting", "doc_count": 1}]}},
                        "verdict": {"m": {"w": {"v": {"buckets": [{"key": "strong", "doc_count": 2},
                                                                   {"key": "unlikely", "doc_count": 4}]}}}}}}
                return super().search(body)

        es = AggES()
        counts = Api(config(), es, None, None).counts("house", ["strong", "possible"], ["new"], None)
        self.assertEqual(counts, {"status": {"new": 3, "interesting": 1}, "verdict": {"strong": 2, "unlikely": 4}})
        aggs = es.bodies[0]["aggs"]
        self.assertIn("matches.verdict", json.dumps(aggs["status"]["filter"]))  # tabs count under the verdict filter
        self.assertIn('"status": ["new"]', json.dumps(aggs["verdict"]["filter"]))  # and the reverse

    def test_token_is_generated_once(self):
        cfg = Config()
        cfg.data_dir = self.tmp.name
        cfg.web.token_env = "CASSIOPEIA_TEST_TOKEN_UNSET"
        first = web_token(cfg)
        self.assertEqual(web_token(cfg), first)
        self.assertGreaterEqual(len(first), 12)

    def test_card_without_analysis(self):
        c = card({"_id": "x", "_source": {"transaction": "rent", "price": 900}})
        self.assertEqual((c["match"], c["analyzed"], c["questions"], c["application_message"]), (None, False, [], None))


if __name__ == "__main__":
    unittest.main()

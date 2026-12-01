import json
import unittest

from cassiopeia.embeddings import EmbeddingError, Embedder, search_text
from cassiopeia.rag import Assistant, Retriever, context_block, rrf
from tests.helpers import PROFILE, FakeEmbedder, FakeLLM, FakeResponse, config, http_error


def hit(i, **source):
    return {"_id": i, "_source": {"title": i, **source}}


class Fusion(unittest.TestCase):
    def test_rrf_rewards_agreement(self):
        fused = rrf([[hit("a"), hit("b"), hit("c")], [hit("c"), hit("a"), hit("d")]])
        self.assertEqual([h["_id"] for h in fused], ["a", "c", "b", "d"])


class TwoQueryES:
    """BM25 and kNN return different rankings; records the requests."""

    def __init__(self):
        self.bodies, self.knn_calls = [], []

    def search(self, body):
        self.bodies.append(body)
        if "sort" in body:  # ranked by match score
            return {"hits": {"hits": [hit("top-match")]}}
        return {"hits": {"hits": [hit("bm25-1"), hit("both")]}}

    def knn(self, vector, k, filters=None, source=None):
        self.knn_calls.append((vector, k, filters))
        return {"hits": {"hits": [hit("both"), hit("knn-1")]}}


class Retrieval(unittest.TestCase):
    def test_hybrid_uses_filters_on_both_sides(self):
        es, emb = TwoQueryES(), FakeEmbedder()
        filters = [{"range": {"price": {"lte": 400000}}}]
        hits = Retriever(es, emb).search("grange à aménager", filters, size=3)
        self.assertEqual([h["_id"] for h in hits], ["both", "bm25-1", "knn-1"])  # no prior: keyword and meaning only
        self.assertEqual(es.bodies[0]["query"]["bool"]["filter"], filters)
        self.assertEqual(es.knn_calls[0][2], filters)
        self.assertEqual(emb.calls[0][0], "query")

    def test_keyword_only_when_embeddings_fail(self):
        class Broken:
            def embed(self, texts, kind="document"):
                raise EmbeddingError("HTTP 401")

        logs = []
        hits = Retriever(TwoQueryES(), Broken(), log=logs.append).search("grange", [], size=2)
        self.assertEqual([h["_id"] for h in hits], ["bm25-1", "both"])
        self.assertIn("HTTP 401", logs[0])


class Ask(unittest.TestCase):
    def test_plan_retrieve_answer(self):
        cfg = config()
        cfg.me.profile = "Quiet, near Nantes"
        llm = FakeLLM(plan={"keywords": "appartement balcon", "transaction": "rent", "min_space_m2": None,
                            "max_price": 1100, "near": None, "radius_km": None, "kind": "any", "verdicts": []})
        es = TwoQueryES()
        out = Assistant(cfg, es, llm=llm, embedder=FakeEmbedder()).ask("A flat with a balcony under 1100 a month?")
        self.assertEqual(out["answer"], "Best pick: [leboncoin-3123456789].")
        filters = json.dumps(es.bodies[0]["query"]["bool"]["filter"])
        self.assertIn('"transaction": "rent"', filters)
        self.assertIn('"lte": 1100', filters)
        self.assertIn("[both]", llm.answers[0])
        self.assertIn("[top-match]", llm.answers[0])  # best matches reach broad questions too

    def test_rules_plan_without_claude(self):
        out = Assistant(config(), TwoQueryES()).ask("louer appartement balcon max 1100")
        self.assertIsNone(out["answer"])
        self.assertEqual((out["plan"]["transaction"], out["plan"]["max_price"]), ("rent", 1100))

    def test_context_block(self):
        doc = {"title": "Maison 6 pièces", "transaction": "buy", "price": 389000, "surface_m2": 160, "city": "Vertou",
               "postcode": "44120", "property_type": "maison", "url": "https://x", "status": "interesting",
               "status_note": "love the light", "largest_space_m2": 55, "largest_space_label": "séjour",
               "facts": {"ceiling_m": 3.1}, "analysis": PROFILE,
               "matches": [{"name": "House with a big room", "score": 70, "verdict": "possible",
                            "requirements": [{"status": "met", "text": "A big room"}, {"status": "unknown", "text": "A garden"}]}],
               "market": {"kind": "sale", "delta_pct": -8, "median_m2": 2650, "n": 41, "scope": "town"},
               "commute": [{"place": "Work", "mode": "car", "minutes": 18, "approx": False}]}
        block = context_block({"_id": "leboncoin-1", "_source": doc})
        self.assertTrue(block.startswith("[leboncoin-1] Maison 6 pièces"))
        for text in ("389 000 €", "Largest space: séjour 55 m², ceiling 3,1 m",
                     "Watch 'House with a big room': 70/100 (possible): ✓ A big room, ? A garden",
                     "Price 8% under the median of 41 sales in town", "Work 18 min by car", "User's note: love the light"):
            self.assertIn(text, block)


class Embeddings(unittest.TestCase):
    def test_voyage_request(self):
        seen = []

        def opener(req, timeout):
            seen.append((req.full_url, dict(req.header_items()), json.loads(req.data)))
            return FakeResponse(json.dumps({"data": [{"index": 1, "embedding": [0.0] * 4},
                                                     {"index": 0, "embedding": [1.0] * 4}]}))

        vectors = Embedder("voyage", "voyage-4", api_key="pa-test", dims=4, opener=opener).embed(["a", "b"], "query")
        url, headers, body = seen[0]
        self.assertEqual(url, "https://api.voyageai.com/v1/embeddings")
        self.assertEqual(headers["Authorization"], "Bearer pa-test")
        self.assertEqual((body["input_type"], body["output_dimension"]), ("query", 4))
        self.assertEqual(vectors[0], [1.0] * 4)

    def test_openai_compatible_and_dims_check(self):
        def opener(req, timeout):
            self.assertEqual(req.full_url, "http://ollama:11434/v1/embeddings")
            return FakeResponse(json.dumps({"data": [{"embedding": [0.1] * 3}]}))

        emb = Embedder("openai", "bge-m3", base_url="http://ollama:11434/v1/", dims=1024, opener=opener)
        with self.assertRaises(EmbeddingError) as ctx:
            emb.embed(["x"])
        self.assertIn("3 dimensions", str(ctx.exception))

    def test_http_error(self):
        def opener(req, timeout):
            raise http_error(req.full_url, 401, b"bad key")

        with self.assertRaises(EmbeddingError):
            Embedder("voyage", api_key="x", opener=opener).embed(["x"])

    def test_search_text(self):
        text = search_text({"title": "Appartement T2", "transaction": "rent", "city": "Nantes", "price": 950,
                            "analysis": PROFILE, "largest_space_m2": 22, "largest_space_label": "séjour"})
        self.assertIn("loyer 950 € par mois", text)
        self.assertIn("plus grand espace : séjour 22 m²", text)


if __name__ == "__main__":
    unittest.main()

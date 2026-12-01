import json
import unittest

from cassiopeia.es import ES
from tests.helpers import FakeResponse, http_error


class Recorder:
    def __init__(self, replies):
        self.replies, self.calls = replies, []

    def __call__(self, req, timeout):
        body = json.loads(req.data) if req.data else None
        self.calls.append((req.get_method(), req.full_url, body))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return FakeResponse(json.dumps(reply), content_type="application/json")


class Client(unittest.TestCase):
    def test_creates_missing_indices_and_updates_existing_ones(self):
        rec = Recorder([http_error("x", 404), {"acknowledged": True}, {"cassiopeia-alerts": {}}, {"acknowledged": True}])
        es = ES("http://es:9200", opener=rec, dims=1024)
        self.assertEqual(es.ensure_indices(), ["cassiopeia-listings"])
        method, url, body = rec.calls[1]
        self.assertEqual((method, url), ("PUT", "http://es:9200/cassiopeia-listings"))
        props = body["mappings"]["properties"]
        self.assertEqual(props["embedding"], {"type": "dense_vector", "dims": 1024, "index": True, "similarity": "cosine"})
        self.assertEqual(props["matches"]["type"], "nested")
        self.assertEqual(props["matches"]["properties"]["requirements"], {"type": "object", "enabled": False})
        self.assertEqual(props["analysis"]["properties"]["property"]["properties"]["energy_class"], {"type": "keyword"})
        self.assertEqual(props["transaction"], {"type": "keyword"})
        method, url, body = rec.calls[3]  # alerts index existed: new fields are added, no vector there
        self.assertEqual((method, url), ("PUT", "http://es:9200/cassiopeia-alerts/_mapping"))
        self.assertNotIn("embedding", body["properties"])
        self.assertEqual(body["properties"]["query"], {"type": "percolator"})

    def test_index_created_by_the_other_service_meanwhile(self):
        rec = Recorder([http_error("x", 404), http_error("x", 400, b'{"error": {"type": "resource_already_exists_exception"}}'),
                        {"acknowledged": True}, {"cassiopeia-alerts": {}}, {"acknowledged": True}])
        self.assertEqual(ES("http://es:9200", opener=rec).ensure_indices(), [])

    def test_knn_and_percolate_without_vector(self):
        rec = Recorder([{"hits": {"hits": []}}, {"hits": {"hits": []}}])
        es = ES("http://es:9200", opener=rec)
        es.knn([0.1, 0.2], 5, [{"term": {"status": "new"}}])
        self.assertEqual(rec.calls[0][2]["knn"]["filter"], [{"term": {"status": "new"}}])
        es.percolate({"embedding": [0.1], "matches": []})
        self.assertNotIn("embedding", rec.calls[1][2]["query"]["percolate"]["document"])


if __name__ == "__main__":
    unittest.main()

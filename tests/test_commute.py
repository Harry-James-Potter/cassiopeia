import json
import tempfile
import unittest
import urllib.parse
from pathlib import Path

from cassiopeia.commute import Commute, commute_line
from cassiopeia.config import PlaceCfg
from tests.helpers import FakeResponse


class Trips(unittest.TestCase):
    def test_geocode_route_and_cache(self):
        calls = []

        def opener(req, timeout):
            url = urllib.parse.urlsplit(req.full_url)
            params = dict(urllib.parse.parse_qsl(url.query))
            calls.append((url.path, params))
            if url.path.endswith("/geocodage/search"):
                return FakeResponse(json.dumps({"features": [{"geometry": {"coordinates": [-1.556, 47.214]}}]}))
            return FakeResponse(json.dumps({"duration": 18.4, "timeUnit": "minute", "distance": 12300,
                                            "distanceUnit": "meter"}))

        with tempfile.TemporaryDirectory() as tmp:
            places = [PlaceCfg("Work", "1 place Royale, 44000 Nantes", ["car", "walk", "bike"])]
            commute = Commute(places, Path(tmp) / "c.json", opener=opener, log=lambda *_: None)
            doc = {"location": {"lat": 47.17, "lon": -1.47}, "location_precision": "town"}
            trips = commute.for_listing(doc)
            self.assertEqual(trips[0], {"place": "Work", "mode": "car", "minutes": 18, "km": 12.3, "approx": True})
            self.assertEqual([t["mode"] for t in trips], ["car", "walk"])  # bike not available: skipped
            route = calls[1][1]
            self.assertEqual((route["resource"], route["profile"], route["start"]), ("bdtopo-osrm", "car", "-1.47,47.17"))
            self.assertEqual(calls[2][1]["profile"], "pedestrian")
            commute.for_listing(doc)
            self.assertEqual(len(calls), 3)  # cached
            self.assertEqual(commute_line(trips), "Work ~18 min by car, Work ~18 min on foot")
            self.assertEqual(commute.for_listing({}), [])
            long_walk = [{"place": "Work", "mode": "walk", "minutes": 150, "approx": True}]
            self.assertEqual(commute_line(trips[:1] + long_walk), "Work ~18 min by car")


if __name__ == "__main__":
    unittest.main()

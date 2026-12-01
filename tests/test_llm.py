import copy
import json
import unittest

from cassiopeia.extract.llm import PROFILE_SCHEMA, ClaudeAnalyzer, largest_space, watches_block
from cassiopeia.extract.rules import facts
from tests.helpers import PROFILE, FakeResponse, flat_watch, house_watch, http_error

TEXT = "Belle maison familiale. Séjour de 55 m² très lumineux, hauteur sous plafond 3,10 m. Cuisine fermée."


def reply(obj):
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return FakeResponse(json.dumps({"content": [{"type": "text", "text": text}]}), content_type="application/json")


def schema_objects(schema):
    if schema.get("type") == "object":
        yield schema
        for prop in schema["properties"].values():
            yield from schema_objects(prop)
    elif schema.get("type") == "array":
        yield from schema_objects(schema["items"])


class Profile(unittest.TestCase):
    def test_schema_follows_structured_output_rules(self):
        for obj in schema_objects(PROFILE_SCHEMA):
            self.assertFalse(obj["additionalProperties"])
            self.assertEqual(set(obj["required"]), set(obj["properties"]))

    def test_watches_block(self):
        block = watches_block([flat_watch()])
        self.assertIn("[flat] rent — Flat to rent in Nantes", block)
        self.assertIn("r2: A separate office room (nice to have)", block)

    def test_request(self):
        seen = []

        def opener(req, timeout):
            seen.append((dict(req.header_items()), json.loads(req.data)))
            return reply(PROFILE)

        claude = ClaudeAnalyzer("sk-test", opener=opener, max_images=2, language="English")
        profile = claude.analyze_listing(
            "Maison 6 pièces", TEXT, {"price": 389000, "transaction": "buy"}, facts(TEXT), [house_watch()],
            me_profile="Engineer, moving in January.",
            feedback=[{"status": "rejected", "title": "Maison à Rezé", "note": "next to the motorway"}],
            images=["https://img.example/1.jpg", "https://img.example/plan-rdc.jpg", "https://img.example/2.jpg"])
        headers, body = seen[0]
        self.assertEqual((headers["X-api-key"], headers["Anthropic-version"]), ("sk-test", "2026-10-21"))
        self.assertEqual(body["model"], "claude-haiku-5-5")
        self.assertNotIn("temperature", body)
        self.assertEqual(body["output_config"]["format"]["schema"], PROFILE_SCHEMA)
        content = body["messages"][0]["content"]
        self.assertEqual([b["type"] for b in content], ["image", "image", "text"])
        self.assertEqual(content[0]["source"], {"type": "url", "url": "https://img.example/plan-rdc.jpg"})
        self.assertIn("r1: A room of at least 50 m²", content[2]["text"])
        self.assertIn("Engineer, moving in January.", body["system"])
        self.assertIn("next to the motorway", body["system"])
        self.assertEqual(profile["evaluations"][0]["watch_id"], "house")

    def test_retry_without_images_and_structured_output(self):
        bodies = []

        def opener(req, timeout):
            bodies.append(json.loads(req.data))
            if len(bodies) == 1:
                raise http_error(req.full_url, 400, b'{"error": "could not fetch image"}')
            return reply("Voici : " + json.dumps(PROFILE))

        profile = ClaudeAnalyzer("sk-test", opener=opener).analyze_listing(
            "", TEXT, {}, facts(TEXT), [house_watch()], images=["https://img.example/1.jpg"])
        self.assertEqual(profile["summary"], PROFILE["summary"])
        self.assertNotIn("output_config", bodies[1])
        self.assertIsInstance(bodies[1]["messages"][0]["content"], str)

    def test_errors_do_not_raise(self):
        def opener(req, timeout):
            raise http_error(req.full_url, 529, b"overloaded")

        claude = ClaudeAnalyzer("sk-test", opener=opener)
        self.assertIsNone(claude.analyze_listing("", TEXT, {}, facts(TEXT)))
        self.assertIn("529", claude.last_error)

    def test_answer_uses_the_answer_model(self):
        seen = []

        def opener(req, timeout):
            seen.append(json.loads(req.data))
            return reply("Take [leboncoin-1].")

        claude = ClaudeAnalyzer("sk-test", opener=opener, answer_model="claude-sonnet-5-5")
        self.assertEqual(claude.answer("Which one?", "[leboncoin-1] Maison", "Quiet"), "Take [leboncoin-1].")
        self.assertEqual(seen[0]["model"], "claude-sonnet-5-5")


class LargestSpace(unittest.TestCase):
    def test_claude_size_needs_backing(self):
        self.assertEqual(largest_space(PROFILE, facts(TEXT), TEXT)["m2"], 55)
        invented = copy.deepcopy(PROFILE)
        invented["largest_space"]["area_m2"] = 75
        self.assertEqual(largest_space(invented, facts(TEXT), TEXT)["source"], "rules")  # back to what the text says
        plan = copy.deepcopy(invented)
        plan["largest_space"]["size_source"] = "floor_plan"
        self.assertEqual(largest_space(plan, facts(TEXT), TEXT)["m2"], 75)


if __name__ == "__main__":
    unittest.main()

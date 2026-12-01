import os
import tempfile
import unittest
from pathlib import Path

from cassiopeia.config import load_config
from cassiopeia.matching import requirement_items

ROOT = Path(__file__).resolve().parent.parent


def load_text(text):
    with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as fh:
        fh.write(text)
    try:
        return load_config(fh.name)
    finally:
        os.unlink(fh.name)


class ConfigFile(unittest.TestCase):
    def test_example_loads(self):
        cfg = load_config(str(ROOT / "config.example.toml"), required=True)
        house, flat = cfg.watches
        self.assertEqual((house.id, house.transaction, house.fit_object["length_m"]), ("ping-house", "buy", 2.74))
        self.assertEqual((flat.transaction, flat.max_price), ("rent", 1100))
        self.assertTrue(requirement_items(flat)[2]["nice"])
        self.assertIs(cfg.watch("nantes-flat"), flat)
        self.assertEqual((cfg.places[0].name, cfg.places[0].modes), ("Work", ["car", "walk"]))
        self.assertEqual(cfg.market.dvf_departements, ["44"])
        self.assertEqual((cfg.llm.model, cfg.llm.answer_model, cfg.llm.analyze),
                         ("claude-haiku-5-5", "claude-sonnet-5-5", "matching"))
        self.assertEqual(cfg.mailbox.password_env, "CASSIOPEIA_IMAP_PASSWORD")
        self.assertEqual((cfg.embeddings.provider, cfg.embeddings.dims), ("voyage", 1024))
        self.assertIn("Visale", cfg.me.profile)
        self.assertEqual(cfg.web.port, 8080)

    def test_mistakes_are_reported(self):
        with self.assertRaises(ValueError):
            load_text("[me]\nprofil = 'typo'\n")
        with self.assertRaises(ValueError):
            load_text("[[watch]]\nid = 'a'\ntransaction = 'sell'\n")
        with self.assertRaises(ValueError):
            load_text("[[watch]]\nid = 'a'\n[[watch]]\nid = 'a'\n")
        with self.assertRaises(ValueError):
            load_text("[criteria]\nmin_space_m2 = 50\n")  # the v0.2 section

    def test_env_overrides_es_url(self):
        os.environ["CASSIOPEIA_ES_URL"] = "http://elasticsearch:9200"
        try:
            self.assertEqual(load_config(None).elasticsearch.url, "http://elasticsearch:9200")
        finally:
            del os.environ["CASSIOPEIA_ES_URL"]


if __name__ == "__main__":
    unittest.main()

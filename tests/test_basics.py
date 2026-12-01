import unittest

from cassiopeia.extract.basics import detect_transaction, parse_basics


class Basics(unittest.TestCase):
    def test_alert_card(self):
        b = parse_basics("Maison 6 pièces 160 m²", "389 000 €\nVertou (44120)\nTerrain de 1 200 m²")
        self.assertEqual(b["price"], 389000)
        self.assertEqual(b["surface_m2"], 160)
        self.assertEqual(b["rooms"], 6)
        self.assertEqual(b["postcode"], "44120")
        self.assertEqual(b["city"], "Vertou")
        self.assertEqual(b["land_m2"], 1200)
        self.assertEqual(b["property_type"], "maison")

    def test_price_per_m2_is_not_a_price(self):
        b = parse_basics("", "Soit 3 267 €/m². Prix : 490 000 € FAI.")
        self.assertEqual(b["price"], 490000)

    def test_hectares_and_town_without_parentheses(self):
        b = parse_basics("Longère avec grange", "Sur 1,5 ha. Saint-Sébastien-sur-Loire 44230")
        self.assertEqual(b["land_m2"], 15000)
        self.assertEqual(b["city"], "Saint-Sébastien-sur-Loire")
        self.assertEqual(b["postcode"], "44230")

    def test_town_skips_lowercase_words(self):
        b = parse_basics("Vente Maison individuelle La Meyze (87)", "")
        self.assertEqual(b["city"], "La Meyze")


class Transaction(unittest.TestCase):
    def test_from_url_words_or_price(self):
        self.assertEqual(detect_transaction("https://www.bienici.com/annonce/location/nantes/appartement/3pieces/ag1", ""), "rent")
        self.assertEqual(detect_transaction("https://www.leboncoin.fr/ad/ventes_immobilieres/1", ""), "buy")
        self.assertEqual(detect_transaction("https://agence.fr/bien/123456", "Loyer 950 € charges comprises"), "rent")
        self.assertEqual(detect_transaction("https://www.pap.fr/annonces/maison-clisson-44190-r4321", "Prix : 395 000 €."), "buy")
        self.assertIsNone(detect_transaction("https://agence.fr/bien/123456", "Belle maison"))

    def test_rentals(self):
        b = parse_basics("", "T2 de 44 m² à Nantes (44100), au 3e étage sans ascenseur. Loyer 820 € + 60 € de charges. "
                             "Dépôt de garantie : 820 €.", "rent")
        self.assertEqual((b["price"], b["charges"], b["charges_included"], b["deposit"]), (820, 60, False, 820))
        self.assertEqual((b["surface_m2"], b["rooms"], b["floor"], b["property_type"]), (44, 2, 3, "appartement"))
        b = parse_basics("Studio meublé", "Studio meublé de 22 m² au rez-de-chaussée. 590 € CC.", "rent")
        self.assertEqual((b["price"], b["charges_included"], b["furnished"], b["surface_m2"]), (590, True, True, 22))
        self.assertEqual(parse_basics("Maison T4 90 m²", "", "buy")["property_type"], "maison")


if __name__ == "__main__":
    unittest.main()

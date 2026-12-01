import unittest

from cassiopeia.extract.rules import analyze
from cassiopeia.textnorm import fold


class Fold(unittest.TestCase):
    def test_keeps_length_and_strips_accents(self):
        text = "Séjour 52 m² × 3 d’env."
        self.assertEqual(fold(text), "sejour 52 m2 x 3 d'env.")
        self.assertEqual(len(fold(text)), len(text))


class ReadyRooms(unittest.TestCase):
    def test_living_room_with_ceiling(self):
        f = analyze("Belle maison familiale de 160 m² sur un terrain de 1 200 m². Au rez-de-chaussée, un séjour "
                    "lumineux de 52 m² avec cheminée, cuisine indépendante. Hauteur sous plafond 2,80 m.")
        self.assertEqual(f["best_space_m2"], 52)
        self.assertEqual(f["best_space_kind"], "room")
        self.assertEqual(f["ceiling_m"], 2.8)
        self.assertEqual(f["fit_score"], 75)
        self.assertEqual(f["verdict"], "strong")
        self.assertEqual(f["evidence"], "séjour lumineux de 52 m² avec cheminée")

    def test_parentheses_and_number_first(self):
        self.assertEqual(analyze("Séjour (52 m²) traversant.")["best_space_m2"], 52)
        f = analyze("Belle maison avec 52 m² de pièce de vie.")
        self.assertEqual((f["best_space_m2"], f["best_space_label"]), (52, "pièce de vie"))

    def test_abbreviation_and_compact_units(self):
        self.assertEqual(analyze("Séjour d'env. 55 m² avec poêle.")["best_space_m2"], 55)
        f = analyze("Living-room de 48m2 lumineux")
        self.assertEqual(f["best_space_m2"], 48)
        self.assertEqual(f["verdict"], "possible")

    def test_open_kitchen_is_a_concern(self):
        f = analyze("Une pièce de vie de 70 m² avec cuisine ouverte.")
        self.assertEqual(f["best_space_m2"], 70)
        self.assertIn("open kitchen may be part of that area", f["concerns"])
        self.assertEqual(f["fit_score"], 60)

    def test_size_goes_to_nearest_label(self):
        f = analyze("Au sous-sol : une salle de jeux de 60 m² et un garage.")
        self.assertEqual((f["best_space_label"], f["best_space_kind"]), ("salle de jeux", "room"))
        self.assertEqual(f["verdict"], "strong")

    def test_dimensions_without_area(self):
        f = analyze("Au sous-sol, une salle de jeux de 10 x 5,5 m.")
        self.assertEqual(f["best_space_m2"], 55)
        self.assertEqual((f["length_m"], f["width_m"]), (10, 5.5))
        self.assertEqual(f["verdict"], "strong")

    def test_dimensions_attach_to_stated_area(self):
        f = analyze("Salle de jeux de 55 m² (10 x 5,5 m).")
        self.assertEqual(f["best_space_m2"], 55)
        self.assertEqual(f["length_m"], 10)
        self.assertEqual(f["fit_score"], 80)

    def test_loft_with_high_ceiling(self):
        f = analyze("Loft de 180 m² avec 4 m de hauteur sous plafond.")
        self.assertEqual((f["best_space_m2"], f["ceiling_m"]), (180, 4))
        self.assertEqual(f["verdict"], "strong")


class ConvertibleSpaces(unittest.TestCase):
    def test_full_basement(self):
        f = analyze("Pavillon sur sous-sol complet de 90 m², garage, buanderie.")
        self.assertEqual((f["best_space_m2"], f["best_space_kind"]), (90, "convertible"))
        self.assertEqual(f["fit_score"], 50)
        self.assertIn("full basement", f["flags"])

    def test_low_basement_is_penalised(self):
        f = analyze("Sous-sol de 100 m² avec une hauteur sous plafond de 2,20 m.")
        self.assertEqual(f["ceiling_m"], 2.2)
        self.assertEqual(f["verdict"], "unlikely")
        self.assertIn("ceiling 2.2 m is low", f["concerns"])

    def test_barn_with_ridge_height(self):
        f = analyze("Superbe grange attenante d'environ 120 m² au sol, hauteur sous faîtage 7 m, "
                    "idéale atelier ou salle de jeux.")
        self.assertEqual((f["best_space_m2"], f["ceiling_m"]), (120, 7))
        self.assertEqual(f["fit_score"], 80)

    def test_garages(self):
        self.assertEqual(analyze("Grand garage de 62 m² carrelé")["fit_score"], 60)
        f = analyze("Garage double de 45 m², atelier et cave complètent le bien.")
        self.assertEqual((f["best_space_label"], f["best_space_m2"]), ("garage double", 45))
        self.assertEqual(f["verdict"], "unlikely")

    def test_attic_is_penalised(self):
        self.assertEqual(analyze("Combles aménageables de 60 m².")["fit_score"], 35)

    def test_big_hangar_with_thousands_separator(self):
        self.assertEqual(analyze("Ancien hangar agricole de 1 200 m².")["best_space_m2"], 1200)

    def test_convertible_can_be_switched_off(self):
        f = analyze("Pavillon sur sous-sol complet de 90 m².", accept_convertible=False)
        self.assertIsNone(f["best_space_m2"])
        self.assertEqual(f["verdict"], "unlikely")


class NotARoom(unittest.TestCase):
    def test_total_surface_and_room_counts(self):
        for text in ("Maison 5 pièces 120 m²", "Salon, cuisine et trois chambres sur 150 m².",
                     "Terrain de 2 500 m² et jardin arboré.", "La maison de 140 m² offre une pièce de vie.",
                     "Une salle d'eau de 6 m²."):
            self.assertIsNone(analyze(text)["best_space_m2"], text)

    def test_alert_snippet_without_detail_is_unknown(self):
        f = analyze("Maison 6 pièces 150 m² - 4 chambres", full_text=False)
        self.assertEqual(f["verdict"], "unknown")

    def test_table_tennis_mention(self):
        f = analyze("Le sous-sol accueille actuellement une table de ping-pong.")
        self.assertIn("table tennis mention", f["flags"])
        self.assertIn("ping-pong", f["evidence"])


if __name__ == "__main__":
    unittest.main()

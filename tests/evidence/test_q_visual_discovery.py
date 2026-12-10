import unittest
from tethys_quality.visual_discovery import suggestions

class DiscoveryTests(unittest.TestCase):
    def test_visible_brand_preserved_without_inventing_identity(self):
        refs=[{"source_url":"https://one.example.org/a","title":"Black bottle flip top Ozon"},
              {"source_url":"https://two.example.org/b","title":"Black bottle flip top eBay"},
              {"source_url":"https://irrelevant.example.org/","title":"Kitchen knife"}]
        r=suggestions("Pakman black bottle",refs)
        self.assertEqual(r["queries"][0]["query"],"Pakman black bottle")
        self.assertIn("flip",r["queries"][1]["query"])
        self.assertNotIn("Ozon",r["queries"][1]["query"])
        self.assertFalse(r["identity_verified"])
    def test_no_hint_no_guessed_brand(self):
        self.assertEqual(suggestions("",[{"title":"Nalgene"}])["status"],"insufficient")

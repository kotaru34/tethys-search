# A resolved token is only a source when it left the provider. Measured through the listener
# on 2026-12-29: 7 of 52 counted rows were /goto tokens that came back to a Google page.
import unittest

from tethys_evidence import lens as lg

CARD = ('<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=CAESx">'
        '<span class="Yt787">Bottle model</span></a></div>')

class ProviderPageTests(unittest.TestCase):
    def test_a_token_returning_to_the_provider_is_not_a_source(self):
        parser = lg.parse_page(CARD.encode())
        resolver = lambda u: "https://www.google.com" + u[len("https://www.google.com"):] if u.startswith("https://www.google.com") else u
        out = lg.normalize(parser, "visual_similarity", False, "standard", resolver)
        self.assertEqual(out["matches"], [])
        self.assertEqual(len(out["image_hints"]), 1)

    def test_a_token_decoded_to_an_external_page_is_a_source(self):
        parser = lg.parse_page(CARD.encode())
        out = lg.normalize(parser, "visual_similarity", False, "standard",
                           lambda u: "https://shop.example.com/bottle")
        self.assertEqual(len(out["matches"]), 1)
        self.assertEqual(out["matches"][0]["source_url"], "https://shop.example.com/bottle")

    def test_the_provider_host_check_is_not_applied_to_an_external_host(self):
        self.assertFalse(lg.provider_page("https://shop.example.com/bottle"))
        self.assertTrue(lg.provider_page("https://lens.google.com/x"))
        self.assertTrue(lg.provider_page("https://www.google.com/goto?url=x"))
        # Only the provider's own hosts are the provider. A proxy page reached through a
        # token is a destination, not the provider's result page, so it stays a source.
        self.assertFalse(lg.provider_page("https://translate.goog/x"))
        self.assertFalse(lg.provider_page("https://shop.example.com/bottle"))
        self.assertFalse(lg.provider_page("not a url"))
        self.assertTrue(lg.provider_page("https://www.google.com/x"))
        self.assertTrue(lg.provider_page("https://accounts.google.com/x"))

if __name__ == "__main__":
    unittest.main()

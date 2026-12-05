"""Offline provider diagnostics tests. No upstream network calls."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_probe as p

class ProviderProbeTests(unittest.TestCase):
    def test_select_exact_backend(self):
        class Google: pass
        seen = []
        select = p.strict_selection(lambda c, b: [Google()], Google, "google", seen)
        self.assertIsInstance(select("text", "google")[0], Google)
        self.assertEqual(seen, ["Google"])

    def test_auto_and_misattribution_rejected(self):
        class Google: pass
        class Bing: pass
        select = p.strict_selection(lambda c,b: [Bing()], Google, "google", [])
        for requested in ("auto", "google", "google,bing"):
            with self.subTest(requested=requested), self.assertRaises(RuntimeError):
                select("text", requested)

    def test_multiple_engines_rejected(self):
        class Google: pass
        select = p.strict_selection(lambda c,b: [Google(), Google()], Google, "google", [])
        with self.assertRaises(RuntimeError):
            select("text", "google")

    def test_provenance(self):
        self.assertEqual(p.provenance({"engine": "google", "engines": ["bing", {}]}),
                         {"google", "bing"})
        self.assertEqual(p.provenance({"engine": [], "engines": "duckduckgo"}), set())

    def test_links(self):
        for url in (None, "file:///etc/passwd", "https:///empty", "https://[bad"):
            self.assertFalse(p.valid_link(url))
        self.assertTrue(p.valid_link("https://www.freebsd.org/"))

    def test_error_classes(self):
        for raw, expected in (("CAPTCHA", "captcha"), ("HTTP 403", "forbidden"),
                              ("429", "rate_limited"), ("connection timed out", "timeout"),
                              ("no results found", "no_results")):
            self.assertEqual(p.classify(raw), expected)

if __name__ == "__main__":
    unittest.main()

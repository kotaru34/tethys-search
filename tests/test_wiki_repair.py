"""Offline tests for genuine browser-result detection and Wikipedia gating."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import wiki_repair as w

class WikiRepairTests(unittest.TestCase):
    def test_google_organic(self):
        p = w.SearchDOM("google")
        p.feed('<a href="https://www.freebsd.org/"><h3>FreeBSD</h3></a>'
               '<a href="https://www.google.com/preferences"><h3>Settings</h3></a>'
               '<a href="https://example.org/">Navigation</a>')
        self.assertEqual(p.links, {"https://www.freebsd.org/"})
        self.assertFalse(p.challenge)

    def test_duckduckgo_organic(self):
        p = w.SearchDOM("duckduckgo")
        p.feed('<a href="https://www.freebsd.org/" data-testid="result-title-a">FreeBSD</a>'
               '<a href="https://example.org/">Navigation</a>')
        self.assertEqual(p.links, {"https://www.freebsd.org/"})

    def test_challenge_detection(self):
        for markup in ('<form action="/sorry/index"></form>',
                       '<div id="anomaly-modal"></div>',
                       '<iframe src="https://www.google.com/recaptcha/api"></iframe>'):
            with self.subTest(markup=markup):
                p = w.SearchDOM("google")
                p.feed(markup)
                self.assertTrue(p.challenge)

    def test_wiki_requires_loaded_engine(self):
        with patch.object(w.quality, "get_json", return_value={"engines": []}):
            with self.assertRaises(w.base.GateError):
                w.wiki_gate()

    def test_wiki_requires_both_languages(self):
        config = {"engines": [{"name": "wikipedia", "enabled": True}]}
        rows = [{"engine": "wikipedia", "results": 3, "unresponsive": 0, "expected_domain": True},
                {"engine": "wikipedia", "results": 0, "unresponsive": 0, "expected_domain": False}]
        with patch.object(w.quality, "get_json", return_value=config), patch.object(w.quality, "query", side_effect=rows):
            with self.assertRaises(w.base.GateError):
                w.wiki_gate()

if __name__ == "__main__":
    unittest.main()

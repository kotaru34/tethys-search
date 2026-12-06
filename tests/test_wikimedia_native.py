"""Offline regressions for native Wikimedia setup correction and safe diagnostics."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import wikimedia_native as w

class NativeWikimediaTests(unittest.TestCase):
    def test_log_diagnostics_do_not_return_raw_lines(self):
        raw = ("wikipedia engine requires general.contact_url (SEARXNG_CONTACT_URL)\n"
               "wikidata engine requires general.contact_url (SEARXNG_CONTACT_URL)\n"
               "Engine config error: ambiguous shortcut: wp\n"
               "some private query or header\n")
        self.assertEqual(w.classify_logs(raw), {
            "missing_wikipedia_contact": 1, "missing_wikidata_contact": 1,
            "ambiguous_shortcut": 1})
    def test_candidate_keeps_native_engine_module(self):
        text = w.CANDIDATE.read_text()
        self.assertIn('contact_url: "https://github.com/kotaru34/tethys-search/issues"', text)
        self.assertIn("display_type: [infobox, list]", text)
        self.assertNotIn("engine: mediawiki", text)
    def test_inventory_requires_real_wikipedia(self):
        for config in ({"engines": []},
                       {"engines": [{"name": "wikipedia", "enabled": False}]}):
            with patch.object(w.quality, "get_json", return_value=config):
                with self.assertRaises(w.base.GateError):
                    w.inventory_gate()
    def test_provenance_and_host(self):
        obj = {"results": [
            {"title":"ok", "url":"https://en.wikipedia.org/wiki/FreeBSD", "engines":["wikipedia"]},
            {"title":"fallback", "url":"https://en.wikipedia.org/wiki/Linux", "engines":["bing"]},
            {"title":"spoof", "url":"https://wikipedia.org.example.com/a", "engine":"wikipedia"}],
            "infoboxes": [], "unresponsive_engines": []}
        with patch.object(w.quality, "get_json", return_value=obj):
            row = w.wiki_probe("wikipedia", "FreeBSD", "en")
            self.assertEqual(row["results"], 1)
            self.assertEqual(row["foreign_results"], 1)
            self.assertEqual(row["status"], "failed")

    def test_isolated_wikipedia_filters_spoofed_host(self):
        obj = {"results": [
            {"title":"ok", "url":"https://en.wikipedia.org/wiki/FreeBSD", "engines":["wikipedia"]},
            {"title":"spoof", "url":"https://wikipedia.org.example.com/a", "engine":"wikipedia"}],
            "infoboxes": [], "unresponsive_engines": []}
        with patch.object(w.quality, "get_json", return_value=obj):
            row = w.wiki_probe("wikipedia", "FreeBSD", "en")
            self.assertEqual(row["results"], 1)
            self.assertEqual(row["foreign_results"], 0)
            self.assertEqual(row["status"], "ok")

    def test_infobox_does_not_replace_required_list(self):
        obj = {"results": [], "infoboxes":[{"engine":"wikipedia",
                "urls":[{"url":"https://en.wikipedia.org/wiki/FreeBSD"}]}],
               "unresponsive_engines":[]}
        with patch.object(w.quality, "get_json", return_value=obj):
            self.assertEqual(w.wiki_probe("wikipedia", "FreeBSD", "en")["status"], "failed")
    def test_wikidata_result_provenance(self):
        obj = {"results":[{"title":"FreeBSD","url":"https://www.wikidata.org/wiki/Q34236",
               "engine":"wikidata"}], "infoboxes":[], "unresponsive_engines":[]}
        with patch.object(w.quality, "get_json", return_value=obj):
            self.assertEqual(w.wiki_probe("wikidata", "FreeBSD", "en")["status"], "ok")
    def test_explicit_engine_omits_categories(self):
        obj = {"results": [{"title":"FreeBSD", "url":"https://en.wikipedia.org/wiki/FreeBSD", "engine":"wikipedia"}],
               "infoboxes": [], "unresponsive_engines": []}
        with patch.object(w.quality, "get_json", return_value=obj) as request:
            self.assertEqual(w.wiki_probe("wikipedia", "FreeBSD", "en")["status"], "ok")
            request.assert_called_once_with("/search", {"q":"FreeBSD","format":"json",
                                                       "language":"en","engines":"wikipedia"})

    def test_foreign_engine_error_is_isolation_failure(self):
        obj = {"results": [{"title":"FreeBSD", "url":"https://en.wikipedia.org/wiki/FreeBSD", "engine":"wikipedia"}],
               "infoboxes": [], "unresponsive_engines": [["duckduckgo", "CAPTCHA"]]}
        with patch.object(w.quality, "get_json", return_value=obj):
            row = w.wiki_probe("wikipedia", "FreeBSD", "en")
            self.assertEqual(row["foreign_errors"], 1)
            self.assertEqual(row["results"], 1)
            self.assertEqual(row["status"], "failed")

    def test_general_category_not_added_to_individual_quality_query(self):
        obj = {"results": [], "unresponsive_engines": []}
        with patch.object(w.quality, "get_json", return_value=obj) as request:
            w.quality.query("individual", "FreeBSD", engine="wikipedia")
            request.assert_called_once_with("/search", {"q":"FreeBSD", "format":"json",
                                                        "language":"en", "engines":"wikipedia"})

if __name__ == "__main__":
    unittest.main()

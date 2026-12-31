"""Offline tests for strict engine provenance and quality gates."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import search_quality as q

class QualityTests(unittest.TestCase):
    def row(self, url, engines):
        return {"title": "test", "url": url, "engines": engines}
    def test_wiki_does_not_accept_fallback_or_spoof(self):
        obj = {"results": [self.row("https://en.wikipedia.org/wiki/FreeBSD", ["bing"]),
                           self.row("https://wikipedia.org.evil.example/a", ["wikipedia"]),
                           self.row("https://en.wikipedia.org/wiki/FreeBSD", ["wikipedia"])],
               "unresponsive_engines": []}
        self.assertEqual(q.analyze(obj, "wikipedia")["results"], 1)
    def test_unknown_engine_not_counted(self):
        obj = {"results": [self.row("https://example.com", ["google cse"])],
               "unresponsive_engines": []}
        self.assertEqual(q.analyze(obj, "wikipedia")["results"], 0)
    def test_invalid_engine_types(self):
        self.assertEqual(q.provenance({"engine": [], "engines": ["bing", {}]}), {"bing"})
    def test_unresponsive_blocks_quality(self):
        with self.assertRaises(q.base.GateError):
            q.general_gate({"results": 10, "providers": ["bing", "brave"],
                            "unresponsive": 1, "expected_domain": True})
    def test_yahoo_not_independent_of_bing(self):
        with self.assertRaises(q.base.GateError):
            q.general_gate({"results": 10, "providers": ["bing", "yahoo"],
                            "unresponsive": 0, "expected_domain": True})
    def test_the_independence_flag_is_data_not_an_accident(self):
        # Yahoo answers come from the Bing index. The old gate rejected Bing+Yahoo only
        # because of set membership; the reason is now a table, so it is testable directly.
        self.assertEqual(q.INDEPENDENCE_GROUP["yahoo"], q.INDEPENDENCE_GROUP["bing"])
        row = {"results": 10, "providers": ["bing", "yahoo"], "unresponsive": 0, "expected_domain": True}
        with self.assertRaises(q.base.GateError):
            q.general_gate(row)
        # Two names in different groups are two sources.
        q.general_gate({"results": 10, "providers": ["bing", "brave"], "unresponsive": 0,
                        "expected_domain": True})

    def test_an_unlisted_engine_is_not_a_proxy_for_another(self):
        self.assertEqual(q.distinct_groups(["bing", "startpage"]), ["bing", "startpage"])
        # One engine cannot satisfy a gate that asks for two sources.
        with self.assertRaises(q.base.GateError):
            q.general_gate({"results": 10, "providers": ["brave"], "unresponsive": 0,
                            "expected_domain": True})

    def test_missing_official_source(self):
        with self.assertRaises(q.base.GateError):
            q.general_gate({"results": 10, "providers": ["bing", "brave"],
                            "unresponsive": 0, "expected_domain": False})
    def test_config_gate(self):
        rows = [{"name": e, "enabled": True, "categories": ["general"]} for e in q.ENGINES]
        with patch.object(q, "get_json", return_value={"engines": rows}):
            self.assertEqual(q.config_gate(), sorted(q.ENGINES))
        rows.append({"name": "duckduckgo", "enabled": True, "categories": ["general"]})
        with patch.object(q, "get_json", return_value={"engines": rows}):
            with self.assertRaises(q.base.GateError):
                q.config_gate()

if __name__ == "__main__":
    unittest.main()

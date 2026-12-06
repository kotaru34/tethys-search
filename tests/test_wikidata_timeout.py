"""Offline checks for C002WD; no upstream requests."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import wikidata_timeout as wd

class WikidataTimeoutTests(unittest.TestCase):
    def test_candidate_only_changes_wikidata_timeout(self):
        old = wd.w.CANDIDATE.read_text().splitlines()
        new = wd.CANDIDATE.read_text().splitlines()
        self.assertEqual(new[1:], "\n".join(old[1:]).replace(
            "  - name: wikidata\n    display_type:",
            "  - name: wikidata\n    timeout: 8.0\n    display_type:").splitlines())

    def test_gate_requires_sourced_result(self):
        row = {"foreign_errors": 0, "foreign_results": 0, "status": "ok",
               "elapsed_ms": 4000}
        wd.timeout_gate(row)
        for change in ({"status": "failed"}, {"foreign_errors": 1},
                       {"foreign_results": 1}, {"elapsed_ms": 8500}):
            with self.subTest(change=change), self.assertRaises(wd.base.GateError):
                wd.timeout_gate(dict(row, **change))

    def test_timeout_classification(self):
        obj = {"results": [], "infoboxes": [],
               "unresponsive_engines": [["wikidata", "timeout"]]}
        with patch.object(wd.quality, "get_json", return_value=obj):
            row = wd.w.wiki_probe("wikidata", "FreeBSD", "en")
            self.assertEqual(row["error_classes"], ["timeout"])
            self.assertEqual(row["status"], "failed")

    def test_wikidata_infobox_with_external_result(self):
        obj = {"results": [{"engine":"wikidata", "title":"FreeBSD",
                            "url":"https://www.freebsd.org/"}],
               "infoboxes": [{"engines":["wikidata"], "urls":[
                              {"url":"https://www.wikidata.org/wiki/Q34236"}]}],
               "unresponsive_engines": []}
        with patch.object(wd.quality, "get_json", return_value=obj):
            row = wd.w.wiki_probe("wikidata", "FreeBSD", "en")
            self.assertEqual(row["infoboxes"], 1)
            self.assertEqual(row["status"], "ok")

if __name__ == "__main__":
    unittest.main()

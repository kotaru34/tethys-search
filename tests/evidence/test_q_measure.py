import json
import unittest
from tethys_quality.measure import normalize,assess,target_rank,CASES

class MeasureTests(unittest.TestCase):
    def test_attribution_and_block(self):
        rows,meta=normalize({"results":[{"url":"https://docs.frrouting.org/en/latest/bgp.html","title":"FRR BGP","engine":"google"},
            {"url":"https://other.example.org/","title":"noise","engines":["google","bing"]}],
            "unresponsive_engines":[["google","CAPTCHA"]]}, {"google"})
        self.assertEqual(len(rows),1)
        self.assertEqual(meta["foreign_rows"],1)
        self.assertEqual(meta["blocked_engines"],["google"])
        self.assertEqual(meta["status"],"partial")
    def test_exact_repo_and_doc_paths(self):
        self.assertIsNone(target_rank([{"url":"https://github.com/other/searxng"}],CASES[2]))
        self.assertEqual(target_rank([{"url":"https://github.com/searxng/searxng"}],CASES[2]),1)
        self.assertIsNone(target_rank([{"url":"https://docs.frrouting.org/en/latest/ospf.html"}],CASES[0]))
    def test_no_default_fallback(self):
        def fail(*a,**kw):
            raise AssertionError("network not expected")
        self.assertEqual(assess(fail,CASES[0],())["error"],"no_eligible_engines")
    def test_market_boundary(self):
        raw={"results":[{"url":"https://amazon.de.evil.org/item","title":"no","engine":"duckduckgo"},
            {"url":"https://www.amazon.de/item","title":"yes","engine":"duckduckgo"}]}
        rows,meta=normalize(raw,{"duckduckgo"},market="amazon_de")
        self.assertEqual(len(rows),1)
        self.assertFalse(rows[0]["availability_verified"])
    def test_assess_explicit_languages(self):
        def request(path,fields,timeout):
            self.assertEqual(fields["language"],"de")
            self.assertEqual(fields["engines"],"seznam")
            return 200,"application/json",json.dumps({"results":[{"url":"https://breitbandmessung.de/","title":"Breitbandmessung","engine":"seznam"}],"unresponsive_engines":[]}).encode()
        self.assertEqual(assess(request,CASES[3],("seznam",))["native_target_rank"],1)

import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_search_quality_batch as batch

class BatchTests(unittest.TestCase):
    def test_explicit_engine_attribution(self):
        rows=[{"url":"https://docs.frrouting.org/","title":"FRR","engine":"google"},
              {"url":"https://example.com/","title":"Other","engines":["bing","google"]},
              {"url":"https://example.org/","title":"Unknown"}]
        self.assertEqual(len(batch.normalize({"results":rows},{"google"})),1)
        self.assertEqual(batch.rank_of(batch.normalize({"results":rows},{"google"}),("frrouting.org",)),1)
    def test_domain_boundary(self):
        self.assertIsNone(batch.rank_of([{"url":"https://docs.frrouting.org.example.com/"}],("frrouting.org",)))
    def test_empty_pool_never_contacts_core(self):
        with patch.object(batch,"request") as req:
            self.assertEqual(batch.measure("query","en",())["errors"],["no_loaded_engines"])
            req.assert_not_called()
    def test_blocked_engine_classification(self):
        payload={"unresponsive_engines":[["google","CAPTCHA"],["bing","timeout"],["other","HTTP 429"]]}
        self.assertEqual(batch.blocked_engines(payload,{"google","bing"}),["google"])
        self.assertEqual(batch.error_classes(payload),["blocked_or_rate_limited","timeout"])
    def test_measure_reports_actual_engine_and_target_rank(self):
        data={"results":[{"url":"https://docs.frrouting.org/","title":"BGP docs","engine":"google","content":"BGP configuration"}],"unresponsive_engines":[]}
        with patch.object(batch,"request",return_value=(200,"application/json",json.dumps(data).encode())) as req:
            r=batch.measure("FRRouting BGP","en",("google",),("docs.frrouting.org",))
            self.assertEqual(r["status"],"ok")
            self.assertEqual(r["engines_returned"],["google"])
            self.assertEqual(r["reranked_target_rank"],1)
            self.assertEqual(req.call_args.args[1]["engines"],"google")
            self.assertEqual(req.call_args.args[1]["language"],"en")

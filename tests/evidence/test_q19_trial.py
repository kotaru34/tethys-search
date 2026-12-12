import json
import unittest
from tethys_quality.quick import summarize
from tethys_quality.quick_trial import compare

class Q19TrialTests(unittest.TestCase):
    def test_compare_same_payload_no_retry_after_refusal(self):
        calls=[]
        def request(path,params,timeout):
            calls.append(params["engines"])
            q=params["q"]
            return 200,"application/json",json.dumps({"results":[{"url":"https://example.org/wiki/fixture",
                "title":q+" wiki","content":q+" public reference","engine":"duckduckgo"}],
                "unresponsive_engines":[["seznam","rate limit"]] if len(calls)==1 else []}).encode()
        out=compare(request,summarize,sleep=lambda _:None)
        self.assertIn("seznam",calls[0])
        self.assertTrue(all("seznam" not in p for p in calls[1:]))
        self.assertEqual(len(out),4)
        self.assertNotIn("https://",str(out))
        self.assertNotIn("public reference",str(out))

    def test_one_response_compares_reference_context_with_old_ranker(self):
        from unittest.mock import Mock
        url="https://en.wikipedia.org/wiki/FreeBSD"
        payload={"results":[{"title":"FreeBSD","content":"Free and open-source Unix-like operating system","url":url,"engine":"wikipedia"}],
                 "infoboxes":[{"infobox":"FreeBSD","id":url,"content":"FreeBSD descends from the Berkeley Software Distribution and supports multiple architectures.",
                               "engine":"wikipedia","engines":["wikipedia"],"urls":[{"url":url}]}],
                 "unresponsive_engines":[["wikidata","timeout"]]}
        req=Mock(return_value=(200,"application/json",json.dumps(payload).encode()))
        def baseline(rows,q,limit,budget):
            self.assertEqual(budget,4000)
            return summarize(rows,q,limit,budget)|{"status":"ambiguous"}
        out=compare(req,baseline,sleep=lambda _:None,cases=(("wiki","FreeBSD","wiki","en",("en.wikipedia.org",)),),budget=4000)
        self.assertEqual(out["wiki"]["baseline_status"],"ambiguous")
        self.assertEqual(out["wiki"]["candidate_effective_status"],"partial")
        self.assertFalse(out["wiki"]["candidate_competing_contexts"])
        self.assertEqual(out["wiki"]["candidate_evidence_url_count"],1)
        self.assertNotIn("https://",str(out))
        req.assert_called_once()

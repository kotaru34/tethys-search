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

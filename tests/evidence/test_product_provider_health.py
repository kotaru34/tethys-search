import json
import unittest
from tethys_quality.provider_health import classify_reason,cse_metrics,failures
from tethys_quality.measure import normalize

class ProviderHealthTests(unittest.TestCase):
    def test_suspended_and_raw_exception_distinguished(self):
        self.assertEqual(classify_reason("Suspended: too many requests"),("rate_limited",True))
        self.assertEqual(classify_reason("searx.exceptions.SearxEngineTooManyRequestsException"),("rate_limited",False))
        self.assertEqual(failures([["google cse","Suspended: too many requests"],["foreign","429"]],{"google cse"}),
            [{"engine":"google cse","reason":"rate_limited","suspended":True}])
        rows,meta=normalize({"results":[],"unresponsive_engines":[["google cse","Suspended: too many requests"]]}, {"google cse"})
        self.assertEqual(meta["blocked_engines"],["google cse"])
        self.assertEqual(meta["engine_failures"][0]["reason"],"rate_limited")
    def test_cse_metrics_redacts_parameters_and_distinguishes_stages(self):
        rows={"google cse":[{"filename":"searx/engines/google_cse.py","function":"_cse_token","exception_classname":"SearxEngineTooManyRequestsException","log_parameters":["secret value"]},
                            {"filename":"searx/engines/google_cse.py","function":"response","exception_classname":"SearxEngineTooManyRequestsException","log_parameters":["private query"]}]}
        result=cse_metrics(rows)
        self.assertEqual({x["mechanism"] for x in result["google cse"]["observations"]},{"http_429","json_error_429"})
        self.assertNotIn("secret",json.dumps(result))
        self.assertNotIn("private query",json.dumps(result))
        self.assertEqual(result["google cse images"]["retained_contexts"],0)

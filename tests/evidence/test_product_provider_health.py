import json
import unittest
from tethys_quality.provider_health import classify_reason,cse_metrics,cse_assessment,failures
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

    def test_attribution_does_not_guess_from_generic_processor(self):
        rows={"google cse":[{"filename":"searx/search/processors/online.py","function":"search","exception_classname":"searx.exceptions.SearxEngineTooManyRequestsException","percentage":55,"secondary":False}]}
        result=cse_metrics(rows)
        assessment=cse_assessment(result)
        self.assertEqual(assessment["google cse"]["attribution"],"not_distinguished")
        self.assertEqual(assessment["google cse"]["current_suspension"],"unknown")
        self.assertEqual(assessment["google cse"]["quota_scope"],"unknown")
        self.assertEqual(result["google cse"]["observations"][0]["rounded_percentage"],55)
        self.assertEqual(assessment["google cse images"]["attribution"],"no_retained_rate_limit_context")

    def test_url_failure_code_is_useful_without_raw_payload(self):
        from tethys_evidence.gateway_dispatch import public_response
        out=public_response("visual_search",{"status":"unavailable","error":"image_http_status","stage":"image_acquisition","data_b64":"raw_private_image"})
        self.assertEqual(out["stage"],"image_acquisition")
        self.assertEqual(out["error"],"image_http_status")
        self.assertNotIn("raw_private_image",str(out))
        out=public_response("visual_search",{"status":"unavailable","error":"private provider text","stage":"private URL"})
        self.assertEqual(out["error"],"backend_unavailable")
        self.assertNotIn("stage",out)

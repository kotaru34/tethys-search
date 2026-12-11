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

    def test_metrics_policy_inherited_explicit_or_unknown(self):
        from tethys_quality.provider_health import cse_settings_context
        from tethys_quality.policy import extended_production_settings
        config=extended_production_settings(["sepiasearch"])
        row=cse_settings_context(config)
        self.assertEqual(row["configuration"],"recognized_generated_settings")
        self.assertIs(row["metrics_enabled"],True)
        self.assertEqual(row["configured_suspend_seconds"],180)
        config["general"]["enable_metrics"]=False
        config["search"]["suspended_times"]={"SearxEngineTooManyRequests":360}
        row=cse_settings_context(config)
        self.assertIs(row["metrics_enabled"],False)
        self.assertEqual(row["configured_suspend_seconds"],360)
        self.assertEqual(cse_settings_context({})["metrics_enabled"],"unknown")

    def test_secondary_context_does_not_confirm_primary_cause(self):
        metrics=cse_metrics({"google cse":[{"filename":"searx/engines/google_cse.py","function":"response","exception_classname":"SearxEngineTooManyRequestsException","secondary":True,"percentage":125}]})
        self.assertEqual(metrics["google cse"]["observations"][0]["rounded_percentage"],125)
        self.assertEqual(cse_assessment(metrics)["google cse"]["attribution"],"not_distinguished")

    def test_partial_diagnostic_preserves_retained_error_evidence(self):
        from pathlib import Path
        import sys
        from unittest.mock import patch
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
        import c003_cse_diagnostics as diag
        metrics={"google cse":[{"filename":"searx/engines/google_cse.py","function":"response","exception_classname":"SearxEngineTooManyRequestsException"}]}
        with patch.object(diag,"settings_context",return_value={"metrics_enabled":"unknown"}),patch.object(diag,"request",side_effect=[(200,"application/json",json.dumps(metrics).encode()),OSError()]):
            report=diag.collect()
        self.assertEqual(report["status"],"partial")
        self.assertEqual(report["assessment"]["google cse"]["confirmed_mechanisms"],["json_error_429"])
        self.assertEqual(report["metrics_interpretation"],"retained_context_present")

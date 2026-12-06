"""Offline tests for local provider evidence classification."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_error_audit as a

class AuditTests(unittest.TestCase):
    def test_metrics_extracts_status_and_stage_without_raw_parameters(self):
        rows = {"google":[{"function":"_send_http_request",
                           "exception_classname":"SearxEngineAccessDeniedException",
                           "log_parameters":["HTTP error 403", "private query"]}]}
        result = a.summarize_metrics(rows)
        self.assertEqual(result["google"]["observations"], [
            {"stage":"http_transport","classes":["access_denied"],"http_statuses":[403]}])
        self.assertNotIn("private query", str(result))

    def test_logs_distinguish_ddg_adapters(self):
        raw = ("WARNING searx.engines.duckduckgo: CAPTCHA (us-en)\n"
               "ERROR searx.engines.duckduckgo web: failed to load first page JS url\n"
               "DEBUG searx.network.google: HTTP/2 403\n"
               "ERROR searx.engines.bing: HTTP error 429")
        rows = a.summarize_logs(raw)
        self.assertEqual(rows["duckduckgo"]["classes"], {"captcha":1})
        self.assertEqual(rows["duckduckgo web"]["classes"], {"missing_first_page_link":1})
        self.assertEqual(rows["google"]["http_statuses"], {"403":1})
        self.assertNotIn("bing", rows)

    def test_no_guess_when_no_evidence(self):
        self.assertEqual(a.summarize_metrics({})["google"]["observations"], [])
        self.assertEqual(a.status_codes("random number 403"), [])
        self.assertEqual(a.classify("no results"), [])

if __name__ == "__main__":
    unittest.main()

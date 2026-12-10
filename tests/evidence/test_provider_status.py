import unittest
from tethys_evidence.provider_status import searx_reverse_status,error_class

class ProviderStatusTests(unittest.TestCase):
    def test_timeout_not_empty(self):
        r=searx_reverse_status({"results":[],"unresponsive_engines":[["tineye","HTTP request timeout"]]})
        self.assertEqual(r["status"],"unavailable")
        self.assertEqual(r["provider_error_classes"],["timeout"])
    def test_empty_not_success(self):
        r=searx_reverse_status({"results":[],"unresponsive_engines":[]})
        self.assertEqual(r["status"],"insufficient")
    def test_attributed_and_validated(self):
        r=searx_reverse_status({"results":[{"engine":"other","url":"https://example.com/"},
            {"engines":["tineye"],"url":"https://example.org/a"},{"engine":"tineye","url":"https://example.org/a"},
            {"engine":"tineye","url":"http://127.0.0.1/"}],"unresponsive_engines":[]})
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["attributed_matches"],1)
    def test_partial_and_no_untrusted_error_text(self):
        r=searx_reverse_status({"results":[{"engine":"tineye","url":"https://example.org/a"}],
            "unresponsive_engines":[["tineye","403 private-token"],["other","timeout"]]})
        self.assertEqual(r["status"],"partial")
        self.assertEqual(r["provider_error_classes"],["blocked"])
        self.assertNotIn("private-token",str(r))
    def test_unknown(self):
        self.assertEqual(error_class("private detail"),"unknown")
        self.assertEqual(error_class("429 too many requests"),"rate_limited")
        self.assertEqual(error_class("CAPTCHA"),"challenge")

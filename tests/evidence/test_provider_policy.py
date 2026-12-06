import unittest
from tethys_evidence.provider_policy import CAPABILITIES,require_live_upload
from tethys_search.fetch_policy import FetchError

class ProviderPolicyTests(unittest.TestCase):
    def test_trace_keyless(self):
        require_live_upload("trace.moe",None)
        with self.assertRaisesRegex(FetchError,"provider_credentials_disabled"):
            require_live_upload("trace.moe","secret")
    def test_paid_disabled(self):
        for key in (None,"dummy"):
            with self.assertRaisesRegex(FetchError,"paid_provider_disabled"):
                require_live_upload("tineye",key)
    def test_unverified_candidates_not_admitted(self):
        for provider in ("bing_visual","yandex_cbir","google_lens","tineye_searxng","unknown"):
            with self.assertRaisesRegex(FetchError,"provider_not_admitted"):
                require_live_upload(provider,None)
    def test_capability_distinction(self):
        self.assertEqual(CAPABILITIES["tineye_searxng"]["modes"],("duplicate",))
        self.assertEqual(CAPABILITIES["tineye_searxng"]["inputs"],("public_url",))
        self.assertIn("product",CAPABILITIES["bing_visual"]["modes"])
        self.assertEqual(CAPABILITIES["bing_visual"]["state"],"candidate")

import unittest
from unittest.mock import Mock
from tethys_evidence.gateway_contract import Principal,AttachmentVault
from tethys_evidence.gateway_dispatch import Gateway,backend_request,public_response
from tethys_evidence.gateway_backend import validate_backend

class GatewayLanguageTests(unittest.TestCase):
    def test_language_and_budget_preserved(self):
        backend=Mock(return_value={"status":"ok","ranking":"shared_q10","language":"uk","results":[]})
        g=Gateway(AttachmentVault(),backend)
        r=g.execute({"operation":"search","query":"пошук","profile":"standard","language":"uk-UA","max_chars":2000},Principal("u","c"))
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["language"],"uk")
        self.assertEqual(r["ranking"],"shared_q10")
        req=backend.call_args.args[0]
        self.assertEqual(req["language"],"uk")
        self.assertEqual(req["max_chars"],2000)
        self.assertEqual(validate_backend(req),req)
    def test_bad_language_no_provider_request(self):
        backend=Mock()
        r=Gateway(AttachmentVault(),backend).execute({"operation":"search","profile":"standard","query":"x","language":"!google"},Principal("u","c"))
        self.assertEqual(r["status"],"invalid_request")
        backend.assert_not_called()

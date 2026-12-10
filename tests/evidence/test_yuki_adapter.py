import unittest
from unittest.mock import Mock
from tethys_evidence.gateway_contract import Principal
from tethys_evidence.yuki_adapter import TOOL,AuthorizedVisual,ToolSession

class YukiAdapterTests(unittest.TestCase):
    def setUp(self):
        self.p=Principal("user","chat",("standard","private","tor"))
        self.client=Mock()
        self.client.search_web.return_value={"status":"ok"}
        self.grant=AuthorizedVisual(self.p,"img_test","product","grant_test",(0,0,500,500))
        self.session=ToolSession(self.client,self.p,[self.grant])
        self.row={"operation":"reverse_image","profile":"standard","attachment_id":"img_test","mode":"product","crop":[0,0,500,500]}
    def test_single_tool_hidden_authorization(self):
        self.assertEqual(TOOL["function"]["name"],"search_web")
        props=TOOL["function"]["parameters"]["properties"]
        for key in ("providers","consent_id","user","chat","data_b64"):
            self.assertNotIn(key,props)
        self.assertEqual(self.session.execute(self.row)["status"],"ok")
        self.client.search_web.assert_called_once_with("user","chat",self.row|{"providers":["yandex_cbir"],"consent_id":"grant_test"})
    def test_no_model_forgery(self):
        for row in (self.row|{"consent_id":"forged"},self.row|{"providers":["bing_visual"]},
                    self.row|{"user":"other"},self.row|{"crop":[0,0,1000,1000]},
                    self.row|{"mode":"anime_scene"},self.row|{"profile":"private"}):
            self.assertIn(self.session.execute(row)["status"],("invalid_request","blocked"))
        self.client.search_web.assert_not_called()
    def test_grant_owner(self):
        with self.assertRaises(ValueError):
            ToolSession(self.client,Principal("user","other"),[self.grant])
    def test_text_request_and_error(self):
        row={"operation":"search","profile":"standard","query":"FreeBSD","category":"tech"}
        self.assertEqual(self.session.execute(row)["status"],"ok")
        self.client.search_web.assert_called_once_with("user","chat",row)
        self.client.search_web.side_effect=OSError("sensitive exception")
        self.assertEqual(self.session.execute(row)["error"],"transport_failed")

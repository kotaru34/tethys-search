import base64
import unittest
from unittest.mock import Mock
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.gateway_backend import validate_backend

URL="https://example.org/a.jpg"
DATA=base64.b64encode(b"fixture").decode()
class ProfileVisualGatewayTests(unittest.TestCase):
    def gateway(self):
        backend=Mock(side_effect=lambda row:{"status":"ok","profile":row["profile"],"matches":[{"title":"fixture","source_url":"https://example.org/"}]})
        gw=LocalGateway(backend,profile_search=("private","tor"),profile_fetch=("private","tor"),profile_visual=("tor",))
        return gw,backend
    def call(self,gw,role,action,request,chat="c"):
        return gw.handle(role,{"action":action,"user":"u","chat":chat,"request":request})
    def test_attachment_scope_and_pdf_unchanged(self):
        gw,backend=self.gateway()
        add={"profile":"tor","mime":"image/png","data_b64":DATA}
        self.assertEqual(self.call(gw,"consent","attachment_add",add|{"mime":"application/pdf"})["status"],"blocked")
        self.assertEqual(self.call(gw,"consent","attachment_add",add|{"profile":"private"})["status"],"blocked")
        a=self.call(gw,"consent","attachment_add",add)
        req={"profile":"tor","attachment_id":a["attachment_id"],"mode":"visual_similarity","providers":["iqdb"]}
        grant=self.call(gw,"consent","attachment_grant",req)
        self.assertEqual(grant["profile"],"tor")
        row=req|{"operation":"reverse_image","consent_id":grant["consent_id"]}
        self.assertNotEqual(self.call(gw,"model","execute",row|{"profile":"standard"})["status"],"ok")
        self.assertNotEqual(self.call(gw,"model","execute",row,chat="other")["status"],"ok")
        out=self.call(gw,"model","execute",row)
        self.assertEqual((out["status"],out["profile"]),("ok","tor"))
        self.assertFalse(out["identity_verified"])
        self.assertEqual(backend.call_args.args[0]["profile"],"tor")
        self.assertNotEqual(self.call(gw,"model","execute",row)["status"],"ok")
        backend.assert_called_once()
        self.assertEqual(self.call(gw,"consent","attachment_remove",{"profile":"tor","attachment_id":a["attachment_id"]})["status"],"ok")
    def test_url_bound_and_explicit_provider(self):
        gw,backend=self.gateway()
        req={"profile":"tor","url":URL,"mode":"anime_scene","providers":["trace.moe"]}
        grant=self.call(gw,"consent","url_grant",req)
        row=req|{"operation":"reverse_image","consent_id":grant["consent_id"]}
        self.assertNotEqual(self.call(gw,"model","execute",row|{"url":URL+"2"})["status"],"ok")
        self.assertEqual(self.call(gw,"model","execute",row)["status"],"ok")
        b=backend.call_args.args[0]
        self.assertEqual(b["profile"],"tor")
        self.assertEqual(validate_backend(b,profile_visual=("tor",)),b)
        with self.assertRaises(ValueError):
            validate_backend(b)
    def test_wrong_profile_response(self):
        gw,backend=self.gateway()
        req={"profile":"tor","url":URL,"mode":"visual_similarity","providers":["iqdb"]}
        grant=self.call(gw,"consent","url_grant",req)
        backend.side_effect=None
        backend.return_value={"status":"ok","profile":"standard","matches":[]}
        out=self.call(gw,"model","execute",req|{"operation":"reverse_image","consent_id":grant["consent_id"]})
        self.assertEqual((out["status"],out["profile"]),("unavailable","tor"))

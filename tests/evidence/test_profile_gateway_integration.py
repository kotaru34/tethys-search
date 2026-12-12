import unittest
from unittest.mock import Mock,patch
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.gateway_backend import validate_backend
from tethys_evidence.gateway_dispatch import Gateway
from tethys_evidence.gateway_contract import Principal,AttachmentVault
from tethys_quality.profile_search import validate_admission,seal_matches
from tethys_remote.search_web import SearchWeb

def row(profile="private",**kwargs):
    return {"operation":"search","profile":profile,"category":"wiki","query":"FreeBSD"}|kwargs

def result(profile):
    return {"status":"ok","profile":profile,"results":[{"profile":profile,"url":"https://example.org/","title":"FreeBSD","snippet":"OS","engines":["wikipedia"]}]}

class ProfileGatewayIntegration(unittest.TestCase):
    def setUp(self):
        self.backend=Mock(return_value=result("private"))
        self.local=LocalGateway(self.backend,profile_search=("private","tor"))
    def call(self,request,role="model",action="execute"):
        return self.local.handle(role,{"action":action,"user":"u","chat":"c","request":request})
    def test_default_block_and_enabled_separation(self):
        disabled=LocalGateway(self.backend)
        self.assertEqual(disabled.handle("model",{"action":"execute","user":"u","chat":"c","request":row()})["status"],"blocked")
        self.backend.assert_not_called()
        for profile in ("private","tor"):
            self.backend.return_value=result(profile)
            for _ in range(2):
                out=self.call(row(profile))
                self.assertEqual(out["status"],"ok")
                self.assertEqual(out["profile"],profile)
                self.assertEqual(out["results"][0]["profile"],profile)
                self.assertFalse(out["cache_hit"])
                self.assertEqual(self.backend.call_args.args[0]["operation"],"profile_search_live")
                self.assertEqual(self.backend.call_args.args[0]["profile"],profile)
        self.assertEqual(self.backend.call_count,4)
    def test_scope_and_roles(self):
        for r in (row(operation="fetch"),row(operation="pdf"),row(category="image"),row(refresh=True),row(engines="bing"),row(query="!google x")):
            self.assertEqual(self.call(r)["status"],"unsupported")
        self.assertEqual(self.call(row(),role="consent")["status"],"blocked")
        self.backend.assert_not_called()
        g=Gateway(AttachmentVault(),self.backend,profile_search=("private",))
        self.assertEqual(g.execute(row(),Principal("u","c"))["status"],"blocked")
    def test_wrong_profile_and_nested_profile(self):
        self.backend.return_value=result("standard")
        self.assertEqual(self.call(row())["status"],"unavailable")
        self.backend.return_value=result("private")|{"results":result("tor")["results"]}
        self.assertEqual(self.call(row())["status"],"unavailable")
        self.backend.return_value={"status":"blocked","profile":"private","error":"profile_runtime_unverified"}
        self.assertEqual(self.call(row())["error"],"profile_runtime_unverified")
    def test_backend_admission(self):
        r=row(operation="profile_search_live")
        with self.assertRaises(ValueError):
            validate_backend(r)
        self.assertEqual(validate_backend(r,profile_search=("private",)),r)
        for bad in (r|{"profile":"tor"},r|{"operation":"search_live"},r|{"category":"video"}):
            with self.assertRaises(ValueError):
                validate_backend(bad,profile_search=("private",))
    def test_admission_seal(self):
        a={"profiles":["private","tor"],"runtime_sha256":"a"*64}
        self.assertEqual(validate_admission(a),a)
        for bad in ({"profiles":[],"runtime_sha256":"a"*64},a|{"profiles":["standard"]},a|{"runtime_sha256":"b"},a|{"profiles":["tor","tor"]}):
            with self.assertRaises(ValueError):
                validate_admission(bad)
        with patch("tethys_quality.profile_search.runtime_seal",return_value="a"*64):
            self.assertTrue(seal_matches(None,a))
            self.assertFalse(seal_matches(None,a|{"runtime_sha256":"b"*64}))
    def test_client_profile_and_no_retry(self):
        with patch("tethys_remote.search_web.RemoteClient"):
            client=SearchWeb("host","ca","secret","consent")
        client.model.search_web.return_value=result("private")
        r=client.execute(row(),user="u",chat="c")
        self.assertEqual(r["profile"],"private")
        self.assertEqual(r["status"],"ok")
        client.model.search_web.assert_called_once()
        client.model.search_web.return_value=result("standard")
        self.assertEqual(client.execute(row(),user="u",chat="c")["error"],"backend_profile_mismatch")
        self.assertEqual(client.model.search_web.call_count,2)
        self.assertEqual(client.execute({"operation":"pdf","profile":"private"},user="u",chat="c")["status"],"blocked")
        client.consent.add_attachment.assert_not_called()

if __name__=="__main__":
    unittest.main()

import unittest
from unittest.mock import Mock,patch
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.gateway_backend import validate_backend
from tethys_quality.profile_fetch import execute_fetch
from tethys_quality.profile_search import validate_admission
from tethys_remote.search_web import SearchWeb

def row(role="tor",**kw):
    return {"operation":"fetch","profile":role,"url":"https://www.rfc-editor.org/rfc/rfc2606.html","mode":"auto","max_chars":1000}|kw
def document(role):
    return {"status":"ok","profile":role,"url":row()["url"],"markdown":"# Document\n"+"text "*600,
            "cache_ttl_seconds":60}
class ProfileFetchTests(unittest.TestCase):
    def test_gateway_separate_admission_cache_and_profile(self):
        backend=Mock(return_value=document("tor"))
        gw=LocalGateway(backend,profile_search=("private","tor"),profile_fetch=("tor",))
        def call(req,chat="c",role="model"):
            return gw.handle(role,{"action":"execute","user":"u","chat":chat,"request":req})
        self.assertIn(call(row("private"))["status"],("blocked","unsupported"))
        backend.assert_not_called()
        first=call(row())
        self.assertEqual((first["status"],first["profile"]),("ok","tor"))
        self.assertFalse(first["cache_hit"])
        self.assertEqual(backend.call_args.args[0]["operation"],"profile_fetch_live")
        self.assertTrue(call(row(offset=first["next_offset"]))["cache_hit"])
        backend.assert_called_once()
        backend.return_value=document("standard")
        self.assertEqual(call(row(),chat="different")["status"],"unavailable")
        self.assertEqual(call(row(url="http://127.0.0.1/"))["status"],"invalid_request")
        self.assertEqual(call(row(),role="consent")["status"],"blocked")
    def test_backend_requires_explicit_fetch_admission(self):
        r=row(operation="profile_fetch_live")
        with self.assertRaises(ValueError):
            validate_backend(r,profile_search=("tor",))
        self.assertEqual(validate_backend(r,profile_search=("tor",),profile_fetch=("tor",)),r)
        for bad in (r|{"url":"http://127.0.0.1/"},r|{"smoke":True},r|{"profile":"private"}):
            with self.assertRaises(ValueError):
                validate_backend(bad,profile_search=("tor",),profile_fetch=("tor",))
    def test_runtime_seal_and_no_smoke_bypass(self):
        c=Mock()
        r=row(operation="profile_fetch_live")
        c.validate_job.return_value={k:v for k,v in r.items() if k!="operation"}
        c.job_run.return_value=document("tor")
        a={"profiles":["tor"],"runtime_sha256":"a"*64,"fetch_profiles":["tor"]}
        with patch("tethys_quality.profile_fetch.seal_matches",return_value=False):
            self.assertEqual(execute_fetch(c,r,a)["error"],"profile_runtime_unverified")
        c.job_run.assert_not_called()
        with patch("tethys_quality.profile_fetch.seal_matches",return_value=True):
            self.assertEqual(execute_fetch(c,r,a)["status"],"ok")
            self.assertTrue(c.job_run.call_args.kwargs["admission"]("tor"))
            self.assertFalse(c.job_run.call_args.kwargs["admission"]("private"))
            self.assertNotIn("smoke",c.job_run.call_args.kwargs)
        with patch("tethys_quality.profile_fetch.seal_matches",side_effect=[True,False]):
            self.assertEqual(execute_fetch(c,r,a)["error"],"profile_runtime_unverified")
    def test_client_fetch_profile(self):
        with patch("tethys_remote.search_web.RemoteClient"):
            client=SearchWeb("host","ca","secret","consent")
        client.model.search_web.return_value=document("tor")
        self.assertEqual(client.execute(row(),user="u",chat="c")["profile"],"tor")
        client.model.search_web.return_value=document("standard")
        self.assertEqual(client.execute(row(),user="u",chat="c")["error"],"backend_profile_mismatch")
    def test_fetch_admission_subset(self):
        with self.assertRaises(ValueError):
            validate_admission({"profiles":["tor"],"runtime_sha256":"a"*64,"fetch_profiles":["private"]})

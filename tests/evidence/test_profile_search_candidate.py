import json
import unittest
from unittest.mock import Mock,patch
from types import SimpleNamespace
from tethys_quality.profile_search import execute,compile_search,root_request,MAX_REPLY

class ProfileSearchCandidateTest(unittest.TestCase):
    def row(self,**kw):
        return {"operation":"search","profile":"private","category":"wiki","query":"FreeBSD"}|kw
    def reply(self,engine="wikipedia",url="https://en.wikipedia.org/wiki/FreeBSD"):
        return (200,"application/json",json.dumps({"results":[{"url":url,"title":"FreeBSD","content":"Operating system","engine":engine}],"unresponsive_engines":[]}).encode())
    def test_explicit_admission_and_no_standard_substitution(self):
        request=Mock(return_value=self.reply())
        self.assertEqual(execute(self.row(),request)["status"],"blocked")
        self.assertEqual(execute(self.row(profile="tor"),request,admitted=("private",))["status"],"blocked")
        request.assert_not_called()
        for profile in ("private","tor"):
            request.reset_mock()
            result=execute(self.row(profile=profile),request,admitted=(profile,))
            self.assertEqual(result["status"],"ok")
            self.assertEqual(result["profile"],profile)
            self.assertEqual(result["results"][0]["profile"],profile)
            self.assertEqual(request.call_args.args[0],profile)
            self.assertEqual(request.call_args.args[1]["engines"],"wikipedia,wikidata")
            request.assert_called_once()
    def test_unsupported_operation_fields_category_and_bangs(self):
        request=Mock()
        for kw in ({"operation":"fetch"},{"operation":"quick_lookup"},{"category":"unknown"},
                   {"category":"onion"},{"market":"amazon_de"},{"query":"!google secret"},
                   {"engines":"google"},{"max_results":True},{"refresh":True}):
            self.assertEqual(execute(self.row(**kw),request,admitted=("private",))["status"],"unsupported")
        request.assert_not_called()
    def test_failure_no_retry(self):
        request=Mock(side_effect=OSError("private diagnostic"))
        result=execute(self.row(),request,admitted=("private",))
        self.assertEqual(result,{"profile":"private","status":"unavailable","error":"profile_search_failed"})
        request.assert_called_once()
    def test_foreign_engine_and_local_urls_not_returned(self):
        for engine,url in (("google","https://example.org"),("wikipedia","http://127.0.0.1/"),
                           ("wikipedia","http://example.local/")):
            result=execute(self.row(),Mock(return_value=self.reply(engine,url)),admitted=("private",))
            self.assertEqual(result["results"],[])
            self.assertEqual(result["profile"],"private")
    def test_uses_fixed_worker_and_no_redirect(self):
        c=SimpleNamespace(c4cfg=SimpleNamespace(HOST={"private":("host","192.0.2.1","192.0.2.2"),
                                                      "tor":("host","192.0.2.5","192.0.2.6")}))
        conn=Mock()
        response=conn.getresponse.return_value
        response.status=302
        response.getheader.return_value="text/html"
        factory=Mock(return_value=conn)
        args=compile_search(self.row())[5]
        with patch("tethys_quality.profile_search.os.geteuid",return_value=0),patch("tethys_quality.profile_search.runtime_binding",return_value=("fixed",)):
            result=root_request(c,"private",args,connection=factory)
        factory.assert_called_once_with("192.0.2.2",8080,timeout=25)
        self.assertEqual(conn.request.call_args.args,("POST","/search"))
        self.assertIn(b"q=FreeBSD",conn.request.call_args.kwargs["body"])
        self.assertEqual(result,(302,"text/html",b""))
        response.read.assert_not_called()
        conn.close.assert_called_once()
    def test_bing_only_local_diagnostic_is_not_model_pool(self):
        c=SimpleNamespace(c4cfg=SimpleNamespace(HOST={"tor":("host","192.0.2.5","192.0.2.6")}))
        conn=Mock()
        conn.getresponse.return_value.status=200
        conn.getresponse.return_value.getheader.return_value="application/json"
        conn.getresponse.return_value.read.return_value=b"{}"
        factory=Mock(return_value=conn)
        args=compile_search(self.row(profile="tor"))[5]|{"engines":"bing"}
        with patch("tethys_quality.profile_search.os.geteuid",return_value=0),patch("tethys_quality.profile_search.runtime_binding",return_value=("fixed",)):
            with self.assertRaisesRegex(ValueError,"profile_transport_fields"):
                root_request(c,"tor",args,connection=factory)
            factory.assert_not_called()
            self.assertEqual(root_request(c,"tor",args,connection=factory,diagnostic=True),(200,"application/json",b"{}"))
        factory.assert_called_once()
    def test_transport_refuses_drift_and_large_response(self):
        c=SimpleNamespace(c4cfg=SimpleNamespace(HOST={"tor":("host","192.0.2.5","192.0.2.6")}))
        conn=Mock()
        conn.getresponse.return_value.status=200
        conn.getresponse.return_value.getheader.return_value="application/json"
        conn.getresponse.return_value.read.return_value=b"{}"
        args=compile_search(self.row(profile="tor"))[5]
        with patch("tethys_quality.profile_search.os.geteuid",return_value=0),patch("tethys_quality.profile_search.runtime_binding",side_effect=[("before",),("after",)]):
            with self.assertRaisesRegex(ValueError,"profile_runtime_changed"):
                root_request(c,"tor",args,connection=Mock(return_value=conn))
        conn.getresponse.return_value.read.return_value=b"x"*(MAX_REPLY+1)
        with patch("tethys_quality.profile_search.os.geteuid",return_value=0),patch("tethys_quality.profile_search.runtime_binding",return_value=("fixed",)):
            with self.assertRaisesRegex(ValueError,"profile_response_budget"):
                root_request(c,"tor",args,connection=Mock(return_value=conn))

if __name__=="__main__":
    unittest.main()

import unittest
from unittest.mock import Mock,patch
from tethys_quality.profile_search import execute_lookup,compile_lookup
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.gateway_backend import validate_backend
from test_profile_lookup import row,response

class DocumentLookupTests(unittest.TestCase):
    def test_reads_real_passage_with_provenance(self):
        for role in ("private","tor"):
            request=Mock(return_value=response())
            document=Mock(return_value={"status":"ok","profile":role,"url":"https://arxiv.org/abs/2501.12345",
                      "markdown":"Distributed storage systems replicate data. Distributed storage permits recovery from a failed node."})
            out=execute_lookup(row(profile=role,fetch_top=1),request,admitted=(role,),fetch_document=document)
            self.assertEqual(out["status"],"ok")
            self.assertEqual(out["lookup_mode"],"document_enriched")
            self.assertEqual(out["fetched_documents"],1)
            self.assertEqual(out["evidence"][0]["kind"],"document")
            self.assertEqual(out["evidence"][0]["profile"],role)
            self.assertEqual(out["evidence"][0]["engines"],["arxiv"])
            document.assert_called_once_with(role,"https://arxiv.org/abs/2501.12345")
    def test_failure_retains_preview_and_mismatch_fails_closed(self):
        for bad in ({"status":"blocked","profile":"tor"},{"status":"ok","profile":"tor","url":"https://arxiv.org/abs/2501.12345","markdown":""}):
            r=execute_lookup(row(fetch_top=1),Mock(return_value=response()),admitted=("tor",),fetch_document=Mock(return_value=bad))
            self.assertEqual(r["status"],"partial")
            self.assertEqual(r["fetched_documents"],0)
            self.assertEqual(r["evidence"][0]["kind"],"snippet")
        r=execute_lookup(row(fetch_top=1),Mock(return_value=response()),admitted=("tor",),fetch_document=Mock(return_value={"status":"ok","profile":"standard"}))
        self.assertEqual(r["error"],"backend_profile_mismatch")
        self.assertNotIn("evidence",r)
    def test_two_fetch_budget_and_redirect_provenance(self):
        import json
        code,mime,raw=response()
        payload=json.loads(raw)
        payload["results"].append({"title":"Distributed storage nodes","content":"Distributed storage nodes replicate data.",
                                  "url":"https://arxiv.org/abs/2502.12345","engine":"arxiv"})
        request=Mock(return_value=(code,mime,json.dumps(payload).encode()))
        def doc(role,url):
            return {"status":"ok","profile":role,"url":url+"?ref=source",
                    "markdown":"Distributed storage nodes replicate information across servers."}
        document=Mock(side_effect=doc)
        r=execute_lookup(row(fetch_top=2),request,admitted=("tor",),fetch_document=document)
        self.assertEqual(r["fetch_attempted"],2)
        self.assertEqual(r["fetched_documents"],2)
        self.assertTrue(all(x["profile"]=="tor" and x["engines"]==["arxiv"] for x in r["evidence"]))
        document.reset_mock()
        with patch("tethys_quality.profile_document_lookup.time.monotonic",side_effect=[0,95,96]):
            r=execute_lookup(row(fetch_top=2),request,admitted=("tor",),fetch_document=document)
        self.assertEqual(r["fetch_attempted"],1)
        self.assertIn("lookup_time_budget",r["fetch_errors"])
        self.assertEqual(r["status"],"partial")
    def test_unusable_url_and_empty_terms_are_bounded(self):
        import json
        req=Mock(return_value=response())
        doc=Mock()
        r=execute_lookup(row(query="the",fetch_top=1),req,admitted=("tor",),fetch_document=doc)
        self.assertEqual(r["status"],"invalid_request")
        req.assert_not_called()
        doc.assert_not_called()
        code,mime,raw=response()
        payload=json.loads(raw)
        payload["results"][0]["url"]+="?"+"&".join("k"+str(i)+"=1" for i in range(101))
        req.return_value=(code,mime,json.dumps(payload).encode())
        r=execute_lookup(row(fetch_top=1),req,admitted=("tor",),fetch_document=doc)
        self.assertEqual(r["fetched_documents"],0)
        self.assertIn("source_url_invalid",r["fetch_errors"])
        doc.assert_not_called()
    def test_gateway_and_broker_admission(self):
        backend=Mock(return_value={"status":"ok","profile":"tor","evidence":[],"fetched_documents":1})
        for enabled in (False,True):
            gw=LocalGateway(backend,profile_search=("tor",),profile_fetch=("tor",) if enabled else ())
            out=gw.handle("model",{"action":"execute","user":"u","chat":"c","request":row(fetch_top=1)})
            self.assertEqual(out["status"],"ok" if enabled else "blocked")
        backend.assert_called_once()
        with self.assertRaises(ValueError):
            validate_backend(row(operation="profile_lookup_live",fetch_top=1),profile_search=("tor",))
        validate_backend(row(operation="profile_lookup_live",fetch_top=1),profile_search=("tor",),profile_fetch=("tor",))
        for value in (True,3,-1):
            with self.assertRaises(ValueError):
                compile_lookup(row(fetch_top=value))

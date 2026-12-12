import json
import unittest
from unittest.mock import Mock,patch
from tethys_quality.profile_search import execute_lookup,compile_lookup
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.gateway_backend import validate_backend
from tethys_remote.search_web import SearchWeb

def row(**kw):
    return {"operation":"quick_lookup","profile":"tor","category":"science","query":"distributed storage","max_results":6}|kw
def response():
    return (200,"application/json",json.dumps({"results":[{"title":"Distributed storage systems","content":"Distributed storage replicates data across servers.","url":"https://arxiv.org/abs/2501.12345","engine":"arxiv"}],"unresponsive_engines":[]}).encode())
class LookupTests(unittest.TestCase):
    def test_science_preview_provenance(self):
        request=Mock(return_value=response())
        out=execute_lookup(row(),request,admitted=("tor",))
        self.assertEqual(out["status"],"ok")
        self.assertEqual(out["profile"],"tor")
        self.assertEqual(out["evidence"][0]["profile"],"tor")
        self.assertEqual(out["evidence"][0]["engines"],["arxiv"])
        self.assertEqual(request.call_args.args[0],"tor")
        self.assertEqual(request.call_args.args[1]["engines"],"arxiv")
        self.assertEqual(out["fetched_documents"],0)
        request.assert_called_once()
    def test_refused_or_wrong_scope(self):
        req=Mock()
        self.assertEqual(execute_lookup(row(),req)["status"],"blocked")
        for r in (row(fetch_top=1),row(category="image"),row(max_chars=299),row(max_results=True)):
            self.assertEqual(execute_lookup(r,req,admitted=("tor",))["status"],"unsupported")
        req.assert_not_called()
    def test_gateway_and_broker(self):
        result=execute_lookup(row(),Mock(return_value=response()),admitted=("tor",))
        backend=Mock(return_value=result)
        gw=LocalGateway(backend,profile_search=("tor",))
        def call(req):
            return gw.handle("model",{"action":"execute","user":"u","chat":"c","request":req})
        out=call(row())
        self.assertEqual(out["status"],"ok")
        self.assertEqual(out["evidence"][0]["profile"],"tor")
        backend.assert_called_once_with(row(operation="profile_lookup_live"))
        validate_backend(row(operation="profile_lookup_live"),profile_search=("tor",))
        with self.assertRaises(ValueError):
            validate_backend(row(operation="profile_lookup_live"))
        backend.return_value=dict(result,evidence=[dict(result["evidence"][0],profile="standard")])
        self.assertEqual(call(row())["status"],"unavailable")
    def test_client_preserves_requested_profile(self):
        with patch("tethys_remote.search_web.RemoteClient"):
            client=SearchWeb("host","ca","secret","consent")
        client.model.search_web.return_value=execute_lookup(row(),Mock(return_value=response()),admitted=("tor",))
        self.assertEqual(client.execute(row(),user="u",chat="c")["status"],"ok")
        self.assertEqual(client.execute(row(category="image"),user="u",chat="c")["profile"],"tor")
        client.model.search_web.return_value={"status":"blocked","profile":"tor","error":"profile_lookup_fetch_unavailable"}
        self.assertEqual(client.execute(row(fetch_top=1),user="u",chat="c")["status"],"blocked")
        self.assertEqual(client.model.search_web.call_count,2)
        self.assertEqual(client.model.search_web.call_args.args[2]["fetch_top"],1)

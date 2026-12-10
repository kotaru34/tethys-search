import unittest
from unittest.mock import Mock
from tethys_evidence.gateway_contract import AttachmentVault,Principal,ContractError,public_image_url
from tethys_evidence.gateway_local import LocalGateway
from tethys_evidence.gateway_backend import validate_backend
from tethys_remote.search_web import SearchWeb

URL="https://example.org/picture.jpg"
REQ={"profile":"standard","url":URL,"mode":"visual_similarity","providers":["yandex_cbir"]}

class UrlVisualTests(unittest.TestCase):
    def test_public_url_constraints(self):
        self.assertEqual(public_image_url(URL),URL)
        for url in ("http://example.org/x.jpg","https://127.0.0.1/x.jpg","https://example.org/x.jpg?token=secret","https://example.org/x.jpg#x","https://user:pass@example.org/x.jpg","https://[::1]/x"):
            with self.subTest(url=url),self.assertRaises(ContractError):
                public_image_url(url)
    def test_url_grant_is_bound_and_one_use(self):
        now=[0.0];v=AttachmentVault(clock=lambda:now[0]);p=Principal("user","chat")
        gid=v.grant_url(p,URL,"standard","visual_similarity",["yandex_cbir"])
        for principal,url,providers in ((Principal("other","chat"),URL,["yandex_cbir"]),(p,URL+"2",["yandex_cbir"]),(p,URL,["iqdb"])):
            with self.assertRaises(ContractError):
                v.consume_url(principal,url,"standard","visual_similarity",providers,None,gid)
        self.assertEqual(v.consume_url(p,URL,"standard","visual_similarity",["yandex_cbir"],None,gid),URL)
        with self.assertRaises(ContractError):
            v.consume_url(p,URL,"standard","visual_similarity",["yandex_cbir"],None,gid)
        gid=v.grant_url(p,URL,"standard","visual_similarity",["yandex_cbir"])
        now[0]+=121
        with self.assertRaises(ContractError):
            v.consume_url(p,URL,"standard","visual_similarity",["yandex_cbir"],None,gid)
    def test_end_to_end_url_grant_and_projection(self):
        backend=Mock(return_value={"status":"ok","matches":[{"title":"Fixture","source_url":"https://example.org/source","data_b64":"never_return"}]})
        g=LocalGateway(backend)
        def call(role,action,request,chat="chat"):
            return g.handle(role,{"action":action,"user":"user","chat":chat,"request":request})
        self.assertEqual(call("model","url_grant",REQ)["status"],"blocked")
        grant=call("consent","url_grant",REQ)["consent_id"]
        row=REQ|{"operation":"reverse_image","consent_id":grant}
        self.assertEqual(call("model","execute",row,"other")["status"],"invalid_request")
        out=call("model","execute",row)
        self.assertEqual(out["status"],"ok")
        self.assertNotIn("never_return",str(out))
        backend.assert_called_once()
        forwarded=backend.call_args.args[0]
        self.assertEqual(forwarded["url"],URL)
        self.assertNotIn("data_b64",forwarded)
        self.assertEqual(validate_backend(forwarded),forwarded)
        self.assertEqual(call("model","execute",row)["status"],"invalid_request")
        self.assertEqual(backend.call_count,1)
    def test_client_url_requires_explicit_intent_and_no_attachment(self):
        s=SearchWeb.__new__(SearchWeb);s.consent=Mock();s.model=Mock()
        s.consent.grant_url.return_value={"status":"ok","consent_id":"grant_fixture"}
        s.model.search_web.return_value={"status":"no_results"}
        row={"operation":"reverse_image","mode":"visual_similarity","url":URL}
        self.assertEqual(s.execute(row,user="u",chat="c")["status"],"blocked")
        self.assertEqual(s.execute(row,user="u",chat="c",attachment=b"x",mime="image/png",allow_upload=True)["status"],"invalid_request")
        self.assertEqual(s.execute(row,user="u",chat="c",allow_upload=True)["status"],"no_results")
        s.consent.add_attachment.assert_not_called()
        s.consent.grant_url.assert_called_once()
        s.model.search_web.assert_called_once()

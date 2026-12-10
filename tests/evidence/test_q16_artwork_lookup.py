import unittest
from unittest.mock import Mock,patch
from tethys_evidence.gateway_contract import Principal,AttachmentVault,admitted_visual,visual_destinations,ContractError
from tethys_evidence.gateway_dispatch import Gateway
from tethys_evidence.gateway_backend import validate_backend
from tethys_evidence.gateway_cache import cacheable
from tethys_remote.search_web import SearchWeb,prepare
from tethys_remote.quality import compact

class Q16Tests(unittest.TestCase):
    def test_explicit_destination_and_scope(self):
        self.assertTrue(admitted_visual("visual_similarity",["iqdb"]))
        self.assertFalse(admitted_visual("product",["iqdb"]))
        self.assertFalse(admitted_visual("visual_similarity",["iqdb","yandex_cbir"]))
        with self.assertRaises(ContractError):
            visual_destinations("visual_similarity",["iqdb","yandex_cbir"])
        with self.assertRaises(ContractError):
            visual_destinations("duplicate",["iqdb"])
        p=Principal("user","chat")
        v=AttachmentVault()
        a=v.add(p,"standard","image/jpeg",b"fixture")
        grant=v.grant(p,a,"standard","visual_similarity",["iqdb"])
        backend=Mock(return_value={"status":"ok","matches":[]})
        g=Gateway(v,backend)
        row={"operation":"reverse_image","profile":"standard","attachment_id":a,"mode":"visual_similarity","providers":["iqdb"],"consent_id":grant}
        self.assertEqual(g.execute(row|{"mode":"product"},p)["status"],"unsupported")
        self.assertEqual(g.execute(row,p)["status"],"ok")
        request=backend.call_args.args[0]
        self.assertEqual(request["providers"],["iqdb"])
        validate_backend(request)
        with self.assertRaises(ValueError):
            validate_backend(request|{"mode":"product"})
        self.assertEqual(g.execute(row,p)["status"],"invalid_request")
        backend.assert_called_once()
    def test_client_no_fallback(self):
        with patch("tethys_remote.search_web.RemoteClient") as ctor:
            model,consent=Mock(),Mock()
            ctor.side_effect=[model,consent]
            client=SearchWeb("10.0.0.1","ca","secret","secret")
        consent.add_attachment.return_value={"status":"ok","attachment_id":"img"}
        consent.grant_visual.return_value={"status":"ok","consent_id":"grant"}
        consent.remove_attachment.return_value={"status":"ok"}
        model.search_web.return_value={"status":"unavailable"}
        self.assertEqual(prepare({"operation":"reverse_image","mode":"artwork"})["mode"],"artwork")
        self.assertEqual(client.execute({"operation":"reverse_image","mode":"artwork"},user="u",chat="c",attachment=b"img",mime="image/jpeg",allow_upload=True)["status"],"unavailable")
        self.assertEqual(consent.grant_visual.call_args.args[3:5],("visual_similarity",["iqdb"]))
        self.assertEqual(model.search_web.call_args.args[2]["providers"],["iqdb"])
        model.search_web.assert_called_once()
        consent.remove_attachment.assert_called_once()
    def test_preserve_distinct_generic_titles(self):
        def row(n,score):
            return {"source_url":"https://example.org/"+str(n),"title":"Artwork","evidence":[{"provider":"iqdb","provider_similarity_percent":score}]}
        r=compact({"status":"ok","result_kind":"visual_references","matches":[row(1,45),row(2,91),row(3,90)]},{"operation":"reverse_image","providers":["iqdb"],"max_results":2})
        self.assertEqual([x["source_url"] for x in r["matches"]],["https://example.org/2","https://example.org/3"])
        self.assertFalse(r["market_search_required"])
        self.assertFalse(r["matches"][0]["identity_verified"])
    def test_short_partial_cache(self):
        now=[10.]
        backend=Mock(return_value={"status":"partial","lookup_mode":"fast_preview","evidence":[{"url":"https://example.org","title":"A","excerpt":"B"}],"blocked_engines":["google cse"]})
        g=Gateway(AttachmentVault(),backend,clock=lambda:now[0])
        p=Principal("u","chat")
        row={"operation":"quick_lookup","profile":"standard","query":"FreeBSD"}
        self.assertEqual(g.execute(row,p)["status"],"partial")
        cached=g.execute(row,p)
        self.assertTrue(cached["cache_hit"])
        self.assertEqual(cached["cache_remaining_seconds"],60)
        self.assertEqual(cached["blocked_engines"],["google cse"])
        backend.assert_called_once()
        now[0]+=61
        self.assertFalse(g.execute(row,p)["cache_hit"])
        self.assertEqual(backend.call_count,2)
        self.assertFalse(cacheable("quick_lookup",{"status":"partial","lookup_mode":"fast_preview","profile":"standard","evidence":[]}))

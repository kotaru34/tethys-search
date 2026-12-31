import unittest
from unittest.mock import Mock
from tethys_evidence.gateway_contract import Principal,AttachmentVault
from tethys_evidence.gateway_dispatch import Gateway,public_response
from tethys_evidence.search_policy import search_fields,normalize_search,ENGINE_POOLS

class SearchPolicyTests(unittest.TestCase):
    def test_categories_fixed(self):
        for category,pool in ENGINE_POOLS.items():
            f=search_fields("FreeBSD documentation",category)
            self.assertEqual(f["engines"],",".join(pool))
            self.assertEqual(f["format"],"json")
        for q in ("!google FreeBSD","!!external FreeBSD",":de FreeBSD","！google FreeBSD","x\nfoo","#tag foo",""):
            with self.assertRaises(ValueError):
                search_fields(q,"tech")
    def test_provenance_and_dedupe(self):
        good={"url":"https://github.com/example/project","title":"Project","content":"description","engine":"github"}
        result=normalize_search({"results":[good,good|{"url":good["url"]+"?utm_source=x"},
                                good|{"url":"https://example.com/","engines":["google"]},
                                good|{"url":"http://127.0.0.1/"}],"unresponsive_engines":[]},"git",10)
        self.assertEqual(result["status"],"partial")
        self.assertEqual(len(result["results"]),1)
        self.assertEqual(result["foreign_rows"],1)
        self.assertEqual(result["results"][0]["engines"],["github"])
    def test_market_scope_and_hostname_filter(self):
        f=search_fields("matte black sports bottle","standard","amazon_de")
        self.assertEqual(f["q"],"site:amazon.de matte black sports bottle")
        self.assertNotIn("wikipedia",f["engines"])
        good={"title":"Bottle","engine":"duckduckgo"}
        rows=[good|{"url":"https://www.amazon.de/dp/123"},
              good|{"url":"https://amazon.de.example.com/bottle"},
              good|{"url":"https://www.ozon.ru/product/bottle"},
              good|{"url":"https://www.amazon.com/dp/123"}]
        r=normalize_search({"results":rows,"unresponsive_engines":[]},"standard",10,"amazon_de")
        self.assertEqual([x["url"] for x in r["results"]],["https://www.amazon.de/dp/123"])
        self.assertEqual(r["outside_market_rows"],3)
        self.assertEqual(r["result_kind"],"market_references")
        self.assertFalse(r["results"][0]["availability_verified"])
        self.assertFalse(r["identity_verified"])
    def test_market_invalid_combinations(self):
        for category,market in (("tech","ebay_de"),("standard","ozon"),("standard","amazon.de"),("standard",[])):
            with self.assertRaises(ValueError):
                search_fields("bottle",category,market)
    def test_empty_vs_error(self):
        self.assertEqual(normalize_search({"results":[],"unresponsive_engines":[]},"wiki",10)["status"],"no_results")
        self.assertEqual(normalize_search({"results":[],"unresponsive_engines":[["wikipedia","timeout"]]},"wiki",10)["status"],"unavailable")

class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.v=AttachmentVault(clock=lambda:self.now)
        self.p=Principal("user","chat",("standard","private","tor"))
        self.backend=Mock(return_value={"status":"ok","profile":"standard","results":[]})
        self.g=Gateway(self.v,self.backend,clock=lambda:self.now)
    def search(self,**changes):
        return {"operation":"search","profile":"standard","query":"FreeBSD","category":"tech"}|changes
    def test_fixed_mapping(self):
        r=self.g.execute(self.search(),self.p)
        self.assertEqual(r["status"],"ok")
        self.backend.assert_called_once_with({"operation":"search_live","profile":"standard","query":"FreeBSD","category":"tech","max_results":10})
        self.assertEqual(r["schema_version"],"1.0")
    def test_market_dispatch(self):
        self.backend.return_value={"status":"ok","market":"kleinanzeigen","results":[]}
        r=self.g.execute(self.search(category="standard",market="kleinanzeigen"),self.p)
        self.assertEqual(self.backend.call_args.args[0]["market"],"kleinanzeigen")
        self.assertEqual(r["result_kind"],"market_references")
        self.assertFalse(r["availability_verified"])
        for row in (self.search(market="amazon_de"),self.search(category="standard",market="ozon")):
            self.assertEqual(self.g.execute(row,self.p)["status"],"invalid_request")
        self.assertEqual(self.backend.call_count,1)
    def test_no_untrusted_routing(self):
        for row in (self.search(profile="private"),self.search(profile="tor"),self.search(engines="google"),self.search(query="!google FreeBSD")):
            self.assertIn(self.g.execute(row,self.p)["status"],("blocked","invalid_request"))
        self.backend.assert_not_called()
        self.assertEqual(self.g.execute(self.search(),None)["status"],"blocked")
    def test_fetch_pdf_and_lookup_mapping(self):
        self.g.execute({"operation":"fetch","profile":"standard","url":"https://example.com/"},self.p)
        self.assertEqual(self.backend.call_args.args[0]["operation"],"fetch_live")
        self.g.execute({"operation":"quick_lookup","profile":"standard","query":"FreeBSD","category":"wiki","fetch_top":1},self.p)
        self.assertEqual(self.backend.call_args.args[0]["operation"],"quick_lookup_live")
        a=self.v.add(self.p,"standard","application/pdf",b"%PDF")
        self.g.execute({"operation":"pdf","profile":"standard","attachment_id":a},self.p)
        self.assertEqual(self.backend.call_args.args[0],{"operation":"pdf_text","data_b64":"JVBERg=="})
    def test_attachment_one_shot(self):
        a=self.v.add(self.p,"standard","image/jpeg",b"fixture")
        grant=self.v.grant(self.p,a,"standard","product",["google_lens"])
        row={"operation":"reverse_image","profile":"standard","attachment_id":a,"mode":"product","providers":["google_lens"],"consent_id":grant}
        self.assertEqual(self.g.execute(row,self.p)["status"],"ok")
        self.assertEqual(self.backend.call_args.args[0]["data_b64"],"Zml4dHVyZQ==")
        self.assertEqual(self.backend.call_args.args[0]["operation"],"visual_search")
        self.assertEqual(self.g.execute(row,self.p)["status"],"invalid_request")
        self.backend.assert_called_once()
    def test_provider_outside_its_role_is_refused(self):
        # Admission is by role. Bing Visual is admitted for product; IQDB is not,
        # so it is refused rather than reassigned to another provider.
        a=self.v.add(self.p,"standard","image/jpeg",b"fixture")
        grant=self.v.grant(self.p,a,"standard","visual_similarity",["iqdb"])
        row={"operation":"reverse_image","profile":"standard","attachment_id":a,"mode":"product","providers":["iqdb"],"consent_id":grant}
        self.assertEqual(self.g.execute(row,self.p)["status"],"unsupported")
        self.assertIn(grant,self.v.grants)
        self.backend.assert_not_called()
    def test_user_budget_across_chats(self):
        for i in range(6):
            self.assertEqual(self.g.execute(self.search(),Principal("user","chat"+str(i)))["status"],"ok")
        self.assertEqual(self.g.execute(self.search(),self.p)["status"],"rate_limited")
        self.now+=60
        self.assertEqual(self.g.execute(self.search(),self.p)["status"],"ok")
    def test_concurrency(self):
        self.g.active.acquire()
        try:
            self.assertEqual(self.g.execute(self.search(),self.p)["error"],"backend_busy")
            self.backend.assert_not_called()
        finally:
            self.g.active.release()
    def test_visual_product_label_does_not_verify_offer(self):
        r=public_response("visual_search",{"status":"ok","mode":"product","identity_verified":True,
                         "matches":[{"match_type":"product","title":"Bottle","identity_verified":True,
                                     "availability_verified":True}]})
        self.assertEqual(r["result_kind"],"visual_references")
        self.assertFalse(r["identity_verified"])
        self.assertFalse(r["matches"][0]["availability_verified"])
        self.assertFalse(r["matches"][0]["identity_verified"])
    def test_response_profile_and_projection(self):
        self.backend.return_value={"status":"ok","profile":"private"}
        self.assertEqual(self.g.execute(self.search(),self.p)["status"],"unavailable")
        result=public_response("visual_search",{"status":"partial","matches":[{"title":"Bottle","image_b64":"secret"}],"http_trace":[{"token":"secret"}],"data_b64":"secret"})
        self.assertEqual(result["matches"],[{"title":"Bottle","availability_verified":False,"identity_verified":False}])
        self.assertEqual(result["result_kind"],"visual_references")
        self.assertTrue(result["market_search_required"])
        self.assertFalse(result["availability_verified"])
        self.assertNotIn("http_trace",result)
        self.assertNotIn("data_b64",result)
        with self.assertRaises(ValueError):
            public_response("fetch_live",{"status":"ok","markdown":"x"*300000})

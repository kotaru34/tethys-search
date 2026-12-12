import unittest
from unittest.mock import Mock,patch
from tethys_remote.quality import rerank,compact,url_key,terms
from tethys_remote.search_web import SearchWeb,TOOL

def hit(url,title,snippet=""):
    return {"url":url,"title":title,"snippet":snippet,"engines":["duckduckgo"]}

class QualityTests(unittest.TestCase):
    def test_query_ranking_promotes_relevant_technical_source(self):
        rows=[hit("https://example.com/noise","Linux news","Gaming and desktop"),
              hit("https://kernel.org/doc/","Linux BGP routing documentation","BGP routing configuration"),
              hit("https://example.com/news","Linux","General news")]
        r=rerank(rows,"Linux BGP routing",3)
        self.assertEqual(r[0],rows[1])
        self.assertEqual(rows[0]["title"],"Linux news")
    def test_soft_source_diversity(self):
        rows=[hit("https://a.example.com/a","BGP routing"),
              hit("https://a.example.com/b","BGP routing configuration"),
              hit("https://b.example.com/a","BGP routing")]
        self.assertEqual(rerank(rows,"BGP routing",3)[1],rows[2])
    def test_tracking_dedup_without_losing_variants(self):
        rows=[hit("https://www.ebay.de/itm/123?var=5&_trkparms=long","Bottle"),
              hit("https://www.ebay.de/itm/123?var=5&utm_source=x","Bottle"),
              hit("https://www.ebay.de/itm/123?var=8","Bottle")]
        r=rerank(rows,"bottle",10)
        self.assertEqual(len(r),2)
        self.assertEqual(r[0]["url"],rows[0]["url"])
        self.assertNotEqual(url_key(rows[0]["url"]),url_key(rows[2]["url"]))
    def test_unicode_and_technical_terms(self):
        self.assertIn("freebsd",terms("FreeBSD-14.2"))
        self.assertIn("пляшка",terms("Чорна пляшка"))
        self.assertIn("übertragung",terms("Übertragung"))
    def test_media_provider_order_preserved(self):
        rows=[hit("https://example.com/a","Noise"),hit("https://example.com/b","FreeBSD")]
        r=compact({"status":"ok","results":rows},{"operation":"search","category":"image","query":"FreeBSD"})
        self.assertEqual(r["results"],rows)
    def test_visual_hint_promotes_bottle_and_dedup(self):
        rows=[{"source_url":"https://example.com/chopper","title":"Kitchen chopper","identity_verified":False},
              {"source_url":"https://example.com/bottle","title":"Black sports water bottle flip top","identity_verified":False}]
        result={"status":"partial","result_kind":"visual_references","matches":rows,
                "source_evidence":[dict(rows[1]),{"source_url":"https://example.org/ref","title":"Other bottle"}],
                "image_hints":[{"title":rows[1]["title"]},{"title":"Another shape"}],
                "identity_verified":False,"availability_verified":False}
        r=compact(result,{"operation":"reverse_image","mode":"product","hint":"black sports water bottle"})
        self.assertEqual(r["matches"][0],rows[1])
        self.assertEqual(len(r["source_evidence"]),1)
        self.assertEqual(r["image_hints"],[{"title":"Another shape"}])
        self.assertFalse(r["identity_verified"])
        self.assertFalse(r["availability_verified"])
    def test_visual_no_hint_preserves_order(self):
        rows=[{"source_url":"https://example.com/a","title":"A"},{"source_url":"https://example.com/b","title":"B"}]
        r=compact({"status":"ok","result_kind":"visual_references","matches":rows},{"operation":"reverse_image","mode":"duplicate"})
        self.assertEqual(r["matches"],rows)
    def test_errors_and_fetched_evidence_unchanged(self):
        for result,request in [({"status":"unavailable","error":"backend_failed"},{"operation":"search"}),
                               ({"status":"ok","evidence":[{"excerpt":"original"}]},{"operation":"quick_lookup"})]:
            self.assertEqual(compact(result,request),result)

class ToolTests(unittest.TestCase):
    def setUp(self):
        with patch("tethys_remote.search_web.RemoteClient") as ctor:
            self.model,self.consent=Mock(),Mock()
            ctor.side_effect=[self.model,self.consent]
            self.tool=SearchWeb("10.0.0.10","ca","secret","secret2")
        self.consent.add_attachment.return_value={"status":"ok","attachment_id":"img_fixture"}
        self.consent.grant_visual.return_value={"status":"ok","consent_id":"grant_fixture"}
        self.model.search_web.return_value={"status":"ok","results":[hit("https://example.com/a","Linux")]}
    def test_search_one_call_and_limit(self):
        r=self.tool.execute({"operation":"search","query":"Linux","max_results":2},user="u",chat="c")
        self.assertEqual(len(r["results"]),1)
        self.model.search_web.assert_called_once_with("u","c",{"operation":"search","profile":"standard","query":"Linux","max_results":2})
        self.consent.add_attachment.assert_not_called()
    def test_nonstandard_not_downgraded(self):
        self.model.search_web.return_value={"status":"blocked","profile":"tor"}
        r=self.tool.execute({"operation":"search","profile":"tor","query":"Linux"},user="u",chat="c")
        self.assertEqual(r["profile"],"tor")
        self.assertEqual(r["status"],"blocked")
        self.model.search_web.assert_called_once_with("u","c",{"operation":"search","profile":"tor","query":"Linux","max_results":5})
    def test_pdf_lifecycle(self):
        self.tool.execute({"operation":"pdf"},user="u",chat="c",attachment=b"%PDF",mime="application/pdf")
        self.consent.add_attachment.assert_called_once_with("u","c","application/pdf",b"%PDF")
        self.model.search_web.assert_called_once_with("u","c",{"operation":"pdf","profile":"standard","attachment_id":"img_fixture"})
        self.consent.remove_attachment.assert_called_once_with("u","c","img_fixture")
    def test_visual_consent_and_cleanup(self):
        args={"operation":"reverse_image","mode":"product","hint":"black bottle","max_results":2}
        r=self.tool.execute(args,user="u",chat="c",attachment=b"image",mime="image/jpeg")
        self.assertEqual(r["status"],"blocked")
        self.consent.add_attachment.assert_not_called()
        self.model.search_web.return_value={"status":"unavailable"}
        self.tool.execute(args,user="u",chat="c",attachment=b"image",mime="image/jpeg",allow_upload=True)
        self.consent.grant_visual.assert_called_once_with("u","c","img_fixture","product",["yandex_cbir"],None)
        self.assertEqual(self.model.search_web.call_args.args[2]["consent_id"],"grant_fixture")
        self.consent.remove_attachment.assert_called_once_with("u","c","img_fixture")
    def test_grant_failure_still_removes_attachment(self):
        self.consent.grant_visual.return_value={"status":"blocked"}
        r=self.tool.execute({"operation":"reverse_image","mode":"product"},user="u",chat="c",attachment=b"x",mime="image/jpeg",allow_upload=True)
        self.assertEqual(r["status"],"blocked")
        self.model.search_web.assert_not_called()
        self.consent.remove_attachment.assert_called_once()

    def test_single_schema_and_anime_result_limit(self):
        self.assertEqual(TOOL["function"]["name"],"search_web")
        self.assertNotIn("attachment_id",TOOL["function"]["parameters"]["properties"])
        self.model.search_web.return_value={"status":"ok","matches":[{"title":str(i)} for i in range(10)]}
        r=self.tool.execute({"operation":"reverse_image","mode":"anime_scene","max_results":2},
                            user="u",chat="c",attachment=b"x",mime="image/jpeg",allow_upload=True)
        self.assertEqual(len(r["matches"]),2)
        self.consent.grant_visual.assert_called_once_with("u","c","img_fixture","anime_scene",["trace.moe"],None)

import unittest
from unittest.mock import Mock
from tethys_evidence.gateway_contract import Principal,AttachmentVault
from tethys_evidence.gateway_dispatch import Gateway,public_response
from tethys_evidence.gateway_cache import ReadingCache,MAX_ENTRIES,MAX_BYTES
from tethys_quality.api import execute
import json

class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.now=100
        self.clock=lambda:self.now
        self.p=Principal("user","chat")
        self.v=AttachmentVault(clock=self.clock)
        self.body="# Intro\n"+("one two three\n"*180)+"\n## Release history\nVersion two.\n## Other\nOther text."
        self.backend=Mock(return_value={"status":"ok","profile":"standard","url":"https://example.org/doc","markdown":self.body,"truncated":False,"warnings":[],"cache_ttl_seconds":120})
        self.g=Gateway(self.v,self.backend,clock=self.clock)
    def fetch(self,**kwargs):
        return {"operation":"fetch","profile":"standard","url":"https://example.org/doc","max_chars":1000}|kwargs
    def test_snapshot_pagination_and_budget(self):
        first=self.g.execute(self.fetch(),self.p)
        self.assertEqual(first["status"],"ok")
        self.assertTrue(first["truncated"])
        self.assertFalse(first["snapshot_truncated"])
        self.assertEqual(first["budget"]["remaining"],5)
        self.assertEqual(self.backend.call_args.args[0]["max_chars"],160000)
        second=self.g.execute(self.fetch(offset=first["next_offset"]),self.p)
        self.assertTrue(second["cache_hit"])
        self.assertEqual(second["budget"]["remaining"],5)
        self.assertEqual(first["retrieved_at"],second["retrieved_at"])
        self.assertEqual(first["markdown"]+second["markdown"],self.body[:second["next_offset"]])
        self.backend.assert_called_once()
        third=self.g.execute(self.fetch(section="release history"),self.p)
        self.assertEqual(third["markdown"].strip(),"## Release history\nVersion two.")
        self.assertTrue(third["cache_hit"])
        self.assertNotIn("next_offset",third)
    def test_expired_offset_does_not_refetch_and_scope_isolated(self):
        a=self.g.execute(self.fetch(),self.p)
        for principal in (Principal("other","chat"),Principal("user","other")):
            r=self.g.execute(self.fetch(offset=a["next_offset"]),principal)
            self.assertEqual(r["error"],"snapshot_expired")
        self.now+=121
        r=self.g.execute(self.fetch(offset=a["next_offset"]),self.p)
        self.assertEqual(r["error"],"snapshot_expired")
        self.backend.assert_called_once()
    def test_cache_works_at_rate_limit_and_refresh_is_fresh(self):
        for i in range(6):
            r=self.g.execute(self.fetch(url="https://example.org/doc"+str(i)),self.p)
            self.assertEqual(r["status"],"ok")
        blocked=self.g.execute(self.fetch(),self.p)
        self.assertEqual(blocked["error"],"request_budget")
        self.assertEqual(blocked["budget"]["remaining"],0)
        self.assertEqual(blocked["budget"]["retry_after_seconds"],60)
        cached=self.g.execute(self.fetch(url="https://example.org/doc1"),self.p)
        self.assertTrue(cached["cache_hit"])
        self.assertEqual(cached["budget"]["remaining"],0)
        self.now+=61
        refreshed=self.g.execute(self.fetch(url="https://example.org/doc1",refresh=True),self.p)
        self.assertFalse(refreshed["cache_hit"])
        self.assertEqual(self.backend.call_count,7)
    def test_no_partial_or_failed_cache_and_no_private(self):
        self.backend.return_value={"status":"partial","markdown":"partial","profile":"standard"}
        for _ in range(2):
            self.assertFalse(self.g.execute(self.fetch(),self.p)["cache_hit"])
        self.assertEqual(self.backend.call_count,2)
        r=self.g.execute(self.fetch(profile="private"),self.p)
        self.assertEqual(r["status"],"blocked")
        self.assertEqual(self.backend.call_count,2)
    def test_long_snapshot_and_private_internal_limit(self):
        from tethys_evidence.gateway_backend import validate_backend
        from tethys_evidence.gateway_contract import ContractError,plan
        self.backend.return_value["markdown"]="a"*100000+"\n## Late heading\nImportant content."
        a=self.g.execute(self.fetch(),self.p)
        self.assertEqual(a["snapshot_chars"],len(self.backend.return_value["markdown"]))
        r=self.g.execute(self.fetch(section="Late heading"),self.p)
        self.assertTrue(r["cache_hit"])
        self.assertGreater(r["offset"],48000)
        self.assertIn("Important content.",r["markdown"])
        r=self.g.execute(self.fetch(offset=99000),self.p)
        self.assertTrue(r["cache_hit"])
        validate_backend(self.backend.call_args.args[0])
        with self.assertRaises(ContractError):
            plan(self.fetch(max_chars=160000),self.p,self.v)
        self.backend.assert_called_once()
    def test_origin_no_store_and_legacy_no_cache(self):
        self.backend.return_value["cache_ttl_seconds"]=0
        first=self.g.execute(self.fetch(),self.p)
        self.assertNotIn("next_offset",first)
        self.assertIn("continuation_unavailable",first)
        self.backend.return_value.pop("cache_ttl_seconds")
        second=self.g.execute(self.fetch(),self.p)
        self.assertFalse(second["cache_hit"])
        self.assertEqual(self.backend.call_count,2)
    def test_exact_search_cache_not_across_categories(self):
        self.backend.return_value={"status":"ok","profile":"standard","results":[{"title":"Test","url":"https://example.org/"}]}
        q={"operation":"search","profile":"standard","query":"Test","category":"tech","max_results":3}
        self.assertFalse(self.g.execute(q,self.p)["cache_hit"])
        self.assertTrue(self.g.execute(q,self.p)["cache_hit"])
        self.assertFalse(self.g.execute(q|{"max_results":4},self.p)["cache_hit"])
        self.assertFalse(self.g.execute(q|{"category":"standard"},self.p)["cache_hit"])
        self.assertEqual(self.backend.call_count,3)
    def test_source_truncation_not_hidden(self):
        self.backend.return_value["truncated"]=True
        r=self.g.execute(self.fetch(section="missing heading"),self.p)
        self.assertEqual(r["error"],"section_not_in_snapshot")
        self.assertTrue(r["snapshot_truncated"])
    def test_bounded_cache(self):
        c=ReadingCache(self.clock)
        for i in range(MAX_ENTRIES+20):
            c.put((i,),{"markdown":"x"*150000},120)
        self.assertLessEqual(len(c.entries),MAX_ENTRIES)
        self.assertLessEqual(c.bytes,MAX_BYTES)
        self.assertIsNone(c.get((0,)))
        self.now+=121
        c.prune()
        self.assertEqual(c.bytes,0)
        self.assertEqual(len(c.entries),0)
    def test_pdf_no_text_status(self):
        r=public_response("pdf_text",{"status":"insufficient","pages":[],"page_count":2,"text_layer":"none",
            "ocr_performed":False,"ocr_required":True,"empty_text_pages":[1,2],"text_chars":0})
        self.assertEqual(r["error"],"no_text_layer")
        self.assertTrue(r["ocr_required"])
        self.assertFalse(r["ocr_performed"])

class VideoScopeTests(unittest.TestCase):
    def test_scoped_engine_and_relevance(self):
        rows=[{"url":"https://youtube.com/watch?v=abc","title":"BGP routing tutorial","engine":"youtube"},
              {"url":"https://video.example/w/xyz","title":"Cooking recipes","engine":"sepiasearch"}]
        request=Mock(return_value=(200,"application/json",json.dumps({"results":rows,"unresponsive_engines":[]}).encode()))
        q={"operation":"search","profile":"standard","category":"video","query":"BGP routing tutorial","video_scope":"youtube"}
        r=execute(request,q,video_engines=("youtube","sepiasearch"))
        self.assertEqual(request.call_args.args[1]["engines"],"youtube")
        self.assertEqual(r["video_scope"],"youtube")
        self.assertEqual(len(r["results"]),1)
        request.assert_called_once()
    def test_no_fallback_when_explicit_unavailable(self):
        request=Mock()
        r=execute(request,{"operation":"search","category":"video","query":"BGP","video_scope":"federated"})
        self.assertEqual(r["status"],"unsupported")
        request.assert_not_called()

    def test_explicit_bad_lookup_category(self):
        from tethys_remote.search_web import prepare
        with self.assertRaisesRegex(ValueError,"invalid_lookup_category"):
            prepare({"operation":"quick_lookup","query":"Test","category":"image"})

class ByteBudgetTests(unittest.TestCase):
    def test_utf8_snapshot_wire_budget(self):
        from tethys_evidence.gateway_cache import document_window
        snapshot={"status":"ok","markdown":"😀"*48000,"truncated":False}
        a=document_window(snapshot,{"max_chars":48000})
        self.assertLess(len(json.dumps(a,ensure_ascii=True).encode()),256*1024)
        self.assertEqual(a["markdown"],snapshot["markdown"][:a["next_offset"]])
        b=document_window(snapshot,{"max_chars":48000,"offset":a["next_offset"]})
        self.assertEqual(a["markdown"]+b["markdown"][:len(snapshot["markdown"])-len(a["markdown"])],snapshot["markdown"][:len(a["markdown"])+len(b["markdown"])])

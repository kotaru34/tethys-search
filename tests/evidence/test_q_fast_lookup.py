import json
import unittest
from unittest.mock import Mock
from tethys_quality.api import execute
from tethys_quality.quick import summarize
from tethys_remote.quality import compact

def row(title,text,url):
    return {"title":title,"snippet":text,"url":"https://example.org/"+url}
def response(rows,errors=None):
    return (200,"application/json",json.dumps({"results":[{"title":r["title"],"content":r["snippet"],"url":r["url"],"engine":"duckduckgo"} for r in rows],"unresponsive_engines":errors or []}).encode())

class FastLookupTests(unittest.TestCase):
    def setUp(self):
        self.rows=[row("Aster name meaning","Aster is a name used in baby names and naming traditions.","names"),
                   row("Aster restaurant","Aster is a restaurant serving seasonal meals in Berlin.","restaurant"),
                   row("Aster flower","Aster is a plant with purple flowers blooming in autumn.","plant"),
                   row("Aster | Solar Winds Wiki","Aster is a pilot in Solar Winds, a fictional space game.","game")]
    def test_context_disambiguates(self):
        request=Mock(return_value=response(self.rows))
        r=execute(request,{"operation":"quick_lookup","query":"Aster solar winds"})
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["evidence"][0]["url"],"https://example.org/game")
        self.assertEqual(len(r["evidence"]),1)
        self.assertEqual(r["lookup_mode"],"fast_preview")
        self.assertEqual(request.call_args.args[1]["timeout_limit"],"2.0")
        self.assertEqual(request.call_args.args[1]["engines"],"duckduckgo,seznam,wikipedia")
        request.assert_called_once()
    def test_single_term_preserves_fourth_interpretation(self):
        r=summarize(self.rows,"Aster",5,1100)
        self.assertEqual(r["status"],"ambiguous")
        self.assertEqual(len(r["evidence"]),4)
        self.assertIn("https://example.org/game",[x["url"] for x in r["evidence"]])
        self.assertTrue(all("score" not in x for x in r["evidence"]))
    def test_duplicates_not_confused_with_disagreement(self):
        rows=[row("Aster Solar Winds pilot","Aster pilots a small blue spaceship in Solar Winds game.","a"),
              row("Aster Solar Winds pilot","Aster pilots a small blue spaceship in Solar Winds game.","b")]
        r=summarize(rows,"Aster Solar Winds",5,1100)
        self.assertEqual(len(r["evidence"]),1)
        self.assertEqual(r["evidence"][0]["same_excerpt_url"],"https://example.org/b")
        diff=[row("Router capacity","Router capacity is 16 gigabytes of memory with dual ports.","a"),
              row("Router capacity","Router capacity is 32 gigabytes of memory with dual ports.","b")]
        r=summarize(diff,"Router capacity",5,1100)
        self.assertEqual(len(r["evidence"]),2)
        self.assertTrue(r["possible_numeric_disagreement"])
    def test_no_retry_on_provider_refusal(self):
        req=Mock(return_value=response([], [["duckduckgo","rate limit"],["seznam","timeout"]]))
        r=execute(req,{"operation":"quick_lookup","query":"Aster"})
        self.assertEqual(r["status"],"unavailable")
        req.assert_called_once()
    def test_ordinary_search_not_changed(self):
        req=Mock(return_value=response(self.rows))
        execute(req,{"operation":"search","query":"Aster"})
        self.assertNotIn("timeout_limit",req.call_args.args[1])
    def test_visual_duplicate_precedes_weak_similar(self):
        rows=[{"source_url":"https://example.org/weak","title":"Cooking recipes","description":"","match_type":"visual_similarity"},
              {"source_url":"https://example.org/exact","title":"Unknown artist","description":"","match_type":"duplicate"}]
        r=compact({"status":"ok","result_kind":"visual_references","matches":rows},{"operation":"reverse_image","mode":"visual_similarity","hint":"blue spaceship"},5)
        self.assertEqual([x["source_url"] for x in r["matches"]],["https://example.org/exact"])
        self.assertEqual(r["visual_lead_quality"],"provider_duplicate_leads")

    def test_alias_is_weak_context_signal_not_entity_certification(self):
        r=summarize(self.rows,"Aster sowi",5,1100)
        self.assertEqual(r["evidence"][0]["url"],"https://example.org/game")
    def test_visual_source_lead_not_relabelled(self):
        result={"status":"ok","result_kind":"visual_references",
                "matches":[{"source_url":"https://example.org/weak","title":"Cooking recipes","description":"","match_type":"visual_similarity"}],
                "source_evidence":[{"source_url":"https://example.org/art","title":"Artwork","description":"","match_type":"duplicate"}]}
        r=compact(result,{"operation":"reverse_image","mode":"visual_similarity","hint":"blue spaceship"},5)
        self.assertEqual(r["matches"],[])
        self.assertEqual(r["source_evidence"][0]["match_type"],"duplicate")
        self.assertEqual(r["visual_lead_quality"],"provider_duplicate_leads")

    def test_partial_lookup_preserves_refusal_and_evidence(self):
        req=Mock(return_value=response(self.rows,[["seznam","rate limit"]]))
        r=execute(req,{"operation":"quick_lookup","query":"Aster solar winds"})
        self.assertEqual(r["status"],"partial")
        self.assertEqual(r["blocked_engines"],["seznam"])
        self.assertEqual(r["evidence"][0]["url"],"https://example.org/game")
        req.assert_called_once()

    def test_reference_over_generated_art_and_media(self):
        rows=[
            {"url":"https://pixai.art/en/artwork/123","title":"Aster Solar Winds pilot AI Art","snippet":"Aster Solar Winds pilot with red ears and a blue tail."},
            {"url":"https://www.pinterest.com/pin/123","title":"Aster Solar Winds pilot appearance","snippet":"Aster fanart with red ears and blue tail."},
            {"url":"https://www.youtube.com/shorts/x","title":"Aster Solar Winds pilot appearance","snippet":"Aster video edit and trailer."},
            {"url":"https://example.org/wiki/Aster","title":"Aster | Solar Winds Wiki","snippet":"Aster is a pilot in Solar Winds, a fictional space game."},
            {"url":"https://example.net/wiki/Category:Details","title":"Character details","snippet":"Aster profile appearance file."}]
        r=summarize(rows,"Aster Solar Winds pilot appearance",5,1100)
        self.assertEqual(r["evidence"][0]["url"],"https://example.org/wiki/Aster")
        self.assertTrue(all(x["source_role"] not in ("media","art_or_collection","generated_art") for x in r["evidence"]))
        self.assertEqual(r["weak_sources_omitted"],3)
        r=summarize(rows[:3],"Aster Solar Winds",5,1100)
        self.assertEqual(r["status"],"partial")
        self.assertEqual(r["evidence_quality"],"leads_only")
        r=summarize(rows[:3],"Aster Solar Winds artwork",5,1100)
        self.assertTrue(r["evidence"])
        self.assertNotEqual(r.get("evidence_quality"),"leads_only")

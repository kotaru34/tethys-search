import json
import unittest
from tethys_quality.quick import summarize

def row(title,text,n):
    return {"title":title,"snippet":text,"url":"https://source"+str(n)+".example/wiki/fixture"}

class ContextTests(unittest.TestCase):
    def test_complementary_qualified_passages_are_not_ambiguity(self):
        rows=[row("Aster Solar Winds pilot "+str(i),text,i) for i,text in enumerate((
            "Aster Solar Winds pilot studies orbital navigation and repairs spacecraft during expeditions.",
            "Aster Solar Winds pilot leads the exploration mission and commands the crew.",
            "Aster Solar Winds pilot originates from a mountain settlement and has a long childhood friendship.",
            "Aster Solar Winds pilot has a distinctive uniform with decorative silver embroidery.",
            "Aster Solar Winds pilot carries a map and discovers ancient stations in the outer system."))]
        # Remove arbitrary numbering from titles: separate facts, same query context.
        for r in rows:r["title"]="Aster Solar Winds pilot"
        result=summarize(rows,"Aster Solar Winds pilot",5,1100)
        self.assertEqual(result["status"],"ok")
        self.assertEqual(len(result["evidence"]),3)
        self.assertTrue(all(x["excerpt"] in [r["snippet"] for r in rows] for x in result["evidence"]))
        self.assertFalse(result["possible_numeric_disagreement"])
        self.assertEqual(result["topics_omitted"],2)

    def test_ambiguous_single_term_keeps_distinct_contexts(self):
        rows=[row("Mercury planet","Mercury is a rocky planet orbiting the Sun.",1),
              row("Mercury element","Mercury is a silvery metallic element liquid at room temperature.",2),
              row("Mercury mythology","Mercury is a Roman messenger deity.",3),
              row("Mercury newspaper","Mercury is a regional newspaper published weekly.",4)]
        r=summarize(rows,"Mercury",5,1100)
        self.assertEqual(r["status"],"ambiguous")
        self.assertEqual(len(r["evidence"]),4)

    def test_numeric_pair_kept_under_compact_limit(self):
        rows=[row("Router capacity specification","Router capacity specification covers routing software and port layout.",1),
              row("Router capacity specification","Router capacity specification covers chassis, cooling and firmware.",2),
              row("Router capacity specification","Router capacity specification covers power supply and noise levels.",3),
              row("Router capacity specification","Router capacity specification is 16 gigabytes of memory with dual ports.",4),
              row("Router capacity specification","Router capacity specification is 32 gigabytes of memory with dual ports.",5)]
        r=summarize(rows,"Router capacity specification",3,1100)
        self.assertTrue(r["possible_numeric_disagreement"])
        self.assertEqual(r["status"],"ambiguous")
        self.assertTrue(any("16 gigabytes" in x["excerpt"] for x in r["evidence"]))
        self.assertTrue(any("32 gigabytes" in x["excerpt"] for x in r["evidence"]))

    def test_explicit_larger_budget_retains_extra_passages(self):
        rows=[row("Aster Solar Winds pilot",s,i) for i,s in enumerate((
            "Aster Solar Winds pilot navigates orbital stations.",
            "Aster Solar Winds pilot manages communications.",
            "Aster Solar Winds pilot repairs engines.",
            "Aster Solar Winds pilot explores mountain settlements."))]
        r=summarize(rows,"Aster Solar Winds pilot",5,2400)
        self.assertEqual(len(r["evidence"]),4)
        self.assertEqual(r["status"],"ok")

    def test_exact_wiki_reference_complementary_passages_not_competing(self):
        for title,slug,body,short in (
                ("FreeBSD","FreeBSD","FreeBSD descends from the Berkeley Software Distribution with a long history of development.","Free and open-source Unix-like operating system."),
                ("Львів","Львів","Львів має багатовікову історію та архітектурні пам'ятки.","Місто на заході України."),
                ("Chemnitz","Chemnitz","Chemnitz entwickelte sich im Laufe der Industrialisierung zu einem bedeutenden Standort.","Stadt im Freistaat Sachsen.")):
            with self.subTest(title=title):
                url="https://en.wikipedia.org/wiki/"+slug
                rows=[{"title":title,"snippet":body,"url":url,"kind":"structured"},
                      {"title":title,"snippet":short,"url":url}]
                r=summarize(rows,title,5,4000)
                self.assertEqual(r["status"],"ok")
                self.assertFalse(r["competing_contexts"])
                self.assertEqual(r["evidence_url_count"],1)
                self.assertEqual(len(r["evidence"]),2)

    def test_same_reference_does_not_merge_disambiguation_or_other_pages(self):
        rows=[{"title":"Mercury","snippet":"Mercury may refer to a Roman messenger deity.","kind":"structured","url":"https://en.wikipedia.org/wiki/Mercury"},
              {"title":"Mercury","snippet":"Mercury is a rocky planet orbiting the Sun.","url":"https://en.wikipedia.org/wiki/Mercury"}]
        r=summarize(rows,"Mercury",5,1100)
        self.assertEqual(r["status"],"ambiguous")
        self.assertTrue(r["competing_contexts"])
        rows[0]["snippet"]="Mercury is a Roman messenger deity."
        rows[1]["url"]="https://en.wikipedia.org/wiki/Mercury_(planet)"
        r=summarize(rows,"Mercury",5,1100)
        self.assertTrue(r["competing_contexts"])
        self.assertEqual(r["evidence_url_count"],2)

    def test_wiki_timeout_is_partial_not_ambiguity(self):
        from unittest.mock import Mock
        from tethys_quality.quick import execute_fast
        url="https://en.wikipedia.org/wiki/FreeBSD"
        payload={"results":[{"title":"FreeBSD","content":"Free and open-source Unix-like operating system","url":url,"engine":"wikipedia"}],
                 "infoboxes":[{"infobox":"FreeBSD","id":url,"content":"FreeBSD descends from the Berkeley Software Distribution and supports multiple architectures.",
                               "engine":"wikipedia","engines":["wikipedia"],"urls":[{"url":url}]}],
                 "unresponsive_engines":[["wikidata","timeout"]]}
        req=Mock(return_value=(200,"application/json",json.dumps(payload).encode()))
        r=execute_fast(req,{},"FreeBSD","wiki",5,4000)
        self.assertEqual(r["status"],"partial")
        self.assertFalse(r["competing_contexts"])
        self.assertEqual(r["evidence_url_count"],1)
        self.assertEqual(r["engine_failures"][0]["engine"],"wikidata")
        req.assert_called_once()

    def test_same_reference_numeric_contrast_not_suppressed(self):
        url="https://en.wikipedia.org/wiki/Fixture"
        rows=[{"title":"Fixture","snippet":"Fixture contains 16 gigabytes of memory and supports dual network ports.","url":url,"kind":"structured"},
              {"title":"Fixture","snippet":"Fixture contains 32 gigabytes of memory and supports dual network ports.","url":url}]
        r=summarize(rows,"Fixture",5,1100)
        self.assertTrue(r["possible_numeric_disagreement"])
        self.assertEqual(r["status"],"ambiguous")
        self.assertFalse(r["competing_contexts"])

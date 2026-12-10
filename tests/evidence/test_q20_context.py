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

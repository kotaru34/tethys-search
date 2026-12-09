import json
import unittest
from tethys_quality.policy import POOLS,NATIVE,EXPERIMENTS,trial_settings,fields,repo_name
from tethys_quality.rank import rank,compact_rows,exact_repository

def hit(url,title,snippet=""):
    return {"url":url,"title":title,"snippet":snippet,"engines":["duckduckgo"]}

class PolicyTests(unittest.TestCase):
    def test_native_pools_and_explicit_trials(self):
        cfg=trial_settings("a"*64)
        rows={r["name"]:r for r in cfg["engines"]}
        for name,pool in POOLS.items():
            self.assertTrue(all(not rows[e]["disabled"] for e in pool))
        for name in EXPERIMENTS:
            self.assertTrue(rows[name]["disabled"])
        self.assertIn("it",rows["duckduckgo"]["categories"])
        self.assertEqual(rows["github"]["categories"],["it","repos"])
        self.assertEqual(cfg["server"]["bind_address"],"127.0.0.1")
        self.assertFalse(cfg["server"]["image_proxy"])
        self.assertEqual(cfg["server"]["method"],"POST")
        self.assertIn("tineye",rows)
        self.assertEqual(set(cfg["use_default_settings"]["engines"]["keep_only"]),set(rows))
        self.assertIn("wiki",cfg["categories_as_tabs"])
    def test_fields_language_market_repo(self):
        self.assertEqual(fields("searxng/searxng","git","en")["q"],"repo:searxng/searxng")
        self.assertEqual(fields("лічильник","standard","uk-UA")["language"],"uk")
        self.assertEqual(fields("bottle","standard","de-de","amazon_de")["q"],"site:amazon.de bottle")
        self.assertNotIn("bing,",fields("BGP","tech")["engines"])
        self.assertIsNone(repo_name("some / repo"))
        self.assertIsNone(repo_name("https://evil.example/owner/repo"))
        for q in ("!google x","abc\nx",":de x","#tag x",""):
            with self.assertRaises(ValueError):
                fields(q,"standard")
        with self.assertRaises(ValueError):
            fields("a","standard","xx")

class RankTests(unittest.TestCase):
    def test_noise_and_strong_first(self):
        relevant=hit("https://docs.frrouting.org/en/latest/bgp.html","FRRouting BGP configuration","Routing")
        noise=hit("https://translate.google.com/","Google Translate","Translation")
        self.assertEqual(rank([noise,relevant],"FRRouting BGP configuration")[0],relevant)
        first=hit("https://loe.lviv.ua/","Львівобленерго","Передати показники")
        other=hit("https://other.example.com/","Львівобленерго передати показники лічильника")
        self.assertEqual(rank([first,other],"Львівобленерго передати показники лічильника")[0],first)
    def test_exact_repo(self):
        good=hit("https://github.com/searxng/searxng","searxng/searxng")
        fork=hit("https://github.com/other/searxng","other/searxng","SearXNG")
        self.assertEqual(rank([fork,good],"searxng/searxng",category="git")[0],good)
        self.assertFalse(exact_repository("https://github.com.evil.example/searxng/searxng","searxng/searxng"))
        self.assertFalse(exact_repository("https://github.com/searxng/searxng/issues/1","searxng/searxng"))
    def test_media_and_budget(self):
        rows=[hit("https://example.com/"+str(i),"title","x"*800) for i in range(10)]
        self.assertEqual(rank(rows,"other",3,category="image"),rows[:3])
        out=compact_rows(rows,"title",max_chars=1000)
        self.assertLessEqual(len(json.dumps(out,ensure_ascii=False,separators=(",",":"))),1000)
        self.assertEqual(out[0]["url"],rows[0]["url"])
    def test_tracking_and_input_unchanged(self):
        rows=[hit("https://example.com/a?var=1&utm_source=x","A"),hit("https://example.com/a?var=1","A"),
              hit("https://example.com/a?var=2","A")]
        self.assertEqual(len(rank(rows,"A")),2)
        self.assertIn("utm_source",rows[0]["url"])

    def test_entity_anchor_preserves_native_utility(self):
        a=hit("https://loe.lviv.ua/","Подати показник для побутових клієнтів — Львівобленерго")
        a["engines"]=["duckduckgo","google cse","yahoo"]
        b=hit("https://lez.com.ua/","Передати показники лічильника — Львівенергозбут")
        self.assertEqual(rank([a,b],"Львівобленерго передати показники лічильника")[0],a)
    def test_model_suffix_not_equivalent(self):
        a=hit("https://images.nvidia.com/v100s.pdf","NVIDIA Tesla V100S Datasheet")
        b=hit("https://example.org/v100","NVIDIA Tesla V100 PCIe 32 GB Specs")
        self.assertEqual(rank([a,b],"NVIDIA Tesla V100 PCIe 32 GB datasheet")[0],b)
        self.assertEqual(len(rank([a,b],"NVIDIA Tesla V100 PCIe 32 GB datasheet")),2)
    def test_repeated_document_title_soft_penalty(self):
        a=hit("https://docs.example.org/latest/bgp","BGP configuration documentation")
        b=hit("https://docs.example.org/stable/bgp","BGP configuration documentation")
        c=hit("https://other.example.org/bgp","BGP configuration documentation")
        rows=rank([a,b,c],"BGP configuration documentation")
        self.assertEqual(rows,[a,c,b])

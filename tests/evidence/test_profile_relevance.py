import json
import unittest
from unittest.mock import Mock
from tethys_quality.profile_relevance import screen
from tethys_quality.profile_search import execute

def hit(title,content="",engine="bing",url="https://example.org/a"):
    return {"title":title,"snippet":content,"engines":[engine],"url":url}

class RelevanceTests(unittest.TestCase):
    def test_first_word_noise(self):
        q="latest Debian installation storage documentation"
        rows=[hit("Latest news","Current events"),hit("Debian history","Debian distribution"),
              hit("Debian installation guide","Storage configuration",url="https://example.org/b")]
        out,meta=screen(rows,q)
        self.assertEqual(out,[rows[2]])
        self.assertEqual(meta["weak_bing_rows"],2)
    def test_multilingual_and_identifiers(self):
        for query,good,bad in (
            ("Proxmox ZFS Speicher Konfiguration","ZFS Speicher konfigurieren","Proxmox Nachrichten"),
            ("Налаштування файлової системи FreeBSD","FreeBSD файлова система налаштування","FreeBSD новини"),
            ("Tesla V100 PCIe memory specifications","Tesla V100 PCIe specifications","Tesla cars")):
            with self.subTest(query=query):
                rows=[hit(good),hit(bad)]
                self.assertEqual(screen(rows,query)[0],[rows[0]])
    def test_short_queries_and_other_provider_untouched(self):
        for q in ("FreeBSD","New York","東京の天気"):
            rows=[hit("Other terms")]
            self.assertEqual(screen(rows,q)[0],rows)
        rows=[hit("Different wording",engine="wikipedia")]
        self.assertEqual(screen(rows,"Debian filesystem configuration guide")[0],rows)
    def test_empty_after_screen_has_explicit_status(self):
        raw={"results":[{"title":"Latest news","content":"Today","url":"https://example.org/a","engine":"bing"}],
             "unresponsive_engines":[]}
        request=Mock(return_value=(200,"application/json",json.dumps(raw).encode()))
        row={"operation":"search","profile":"tor","query":"latest Debian storage configuration"}
        result=execute(row,request,admitted=("tor",))
        self.assertEqual(result["status"],"insufficient")
        self.assertEqual(result["results"],[])
        self.assertEqual(result["weak_bing_rows"],1)
        self.assertEqual(result["candidate_count"],1)
        request.assert_called_once()

import unittest
from tethys_evidence.lookup import lookup
from tethys_evidence.lookup_ingest import ingest,structured_rows

URL="https://en.wikipedia.org/wiki/FreeBSD"
BOX={"infobox":"FreeBSD","id":URL,"content":"FreeBSD is a free and open-source Unix-like operating system.",
     "engine":"wikipedia","engines":["wikipedia"],"urls":[{"title":"Wikipedia","url":URL}]}

class LookupIngestTests(unittest.TestCase):
    def test_sparse_results_keep_infobox(self):
        payload={"results":[{"url":URL,"title":"FreeBSD","engine":"wikipedia","content":""}],
                 "infoboxes":[BOX],"unresponsive_engines":[["wikidata","timeout"]]}
        rows,targets,diag=ingest(payload,"wiki","FreeBSD",10)
        self.assertEqual(diag["snippet_sources"],0)
        self.assertEqual(diag["structured_sources"],1)
        self.assertEqual(diag["search_status"],"partial")
        self.assertEqual(targets,[{"url":URL,"title":"FreeBSD"}])
        result=lookup("FreeBSD",rows,max_chars=1000)
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["evidence"][0]["kind"],"structured")
        self.assertEqual(result["evidence"][0]["url"],URL)
    def test_infobox_only_no_list_results(self):
        rows,targets,diag=ingest({"results":[],"infoboxes":[BOX],"unresponsive_engines":[]},"wiki","FreeBSD",5)
        self.assertEqual(len(rows),1)
        self.assertEqual(len(targets),1)
    def test_bad_provenance(self):
        for box in (BOX|{"engine":"google"},BOX|{"engines":["google","wikipedia"]},
                    BOX|{"id":"https://en.wikipedia.org.evil.example/wiki/FreeBSD"},
                    BOX|{"urls":[{"url":"https://example.com/"}]},
                    BOX|{"content":""},BOX|{"id":"http://127.0.0.1/"}):
            self.assertEqual(structured_rows({"infoboxes":[box]},"wiki","FreeBSD"),[])
        self.assertEqual(structured_rows({"infoboxes":[BOX]},"tech","FreeBSD"),[])
        self.assertEqual(structured_rows({"infoboxes":[BOX]},"wiki","Debian"),[])
    def test_wikidata_entity_link_normalization(self):
        box=BOX|{"id":"https://www.wikidata.org/entity/Q123","urls":[{"url":"http://www.wikidata.org/entity/Q123"}],
                 "engine":"wikidata","engines":["wikidata"],"attributes":[{"label":"unverified","value":"99"}]}
        rows=structured_rows({"infoboxes":[box]},"wiki","FreeBSD")
        self.assertEqual(rows[0]["url"],"https://www.wikidata.org/wiki/Q123")
        self.assertNotIn("99",rows[0]["text"])
    def test_empty_snippet_is_fetch_target_not_evidence(self):
        rows,targets,diag=ingest({"results":[{"url":URL,"title":"FreeBSD","engine":"wikipedia","content":""}],
                                 "unresponsive_engines":[]},"wiki","FreeBSD",5)
        self.assertEqual(rows,[])
        self.assertEqual(len(targets),1)
        self.assertEqual(lookup("FreeBSD",rows)["status"],"insufficient")

    def test_exact_entity_title_allows_description_without_repeated_name(self):
        rows=structured_rows({"infoboxes":[BOX|{"content":"A Unix-like operating system."}]},"wiki","FreeBSD")
        evidence=lookup("FreeBSD",rows)["evidence"]
        self.assertEqual(evidence[0]["match_basis"],"exact_structured_entity_title")
        self.assertEqual(evidence[0]["query_coverage"],0)
        rows[0]["kind"]="snippet"
        self.assertEqual(lookup("FreeBSD",rows)["status"],"insufficient")

    def test_query_bearing_document_preferred_to_infobox(self):
        rows=structured_rows({"infoboxes":[BOX]},"wiki","FreeBSD")
        rows.append({"url":URL,"title":"FreeBSD","kind":"document","profile":"standard",
                     "text":"FreeBSD is an operating system. This is a fetched document."})
        result=lookup("FreeBSD",rows)
        self.assertEqual(result["evidence"][0]["kind"],"document")
        self.assertEqual(result,lookup("FreeBSD",list(reversed(rows))))

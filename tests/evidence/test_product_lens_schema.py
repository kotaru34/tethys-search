import unittest
from tethys_evidence.lens import parse_page
from tethys_evidence.visual_normalize import merge_visual

class LensSchemaTest(unittest.TestCase):
    def test_known_structure_without_raw_data(self):
        diagnostic={}
        page=parse_page(b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="https://example.com/item"><div class="Yt787">Sample</div></a></div><a class="Kg0xqe" href="/search?q=private">Private</a><a href="/search?udm=44">Visual</a>',diagnostic)
        self.assertEqual(len(page.rows),1)
        self.assertEqual(diagnostic["visual_containers"],1)
        self.assertEqual(diagnostic["related_cards"],1)
        self.assertEqual(diagnostic["titled_rows"],1)
        self.assertTrue(diagnostic["visual_tab"])
        self.assertFalse(diagnostic["product_tab"])
        diagnostic["raw_secret"]="private"
        result=merge_visual([{"provider":"google_lens","status":"unavailable","error":"visual_schema_changed","http_trace":[{"method":"GET","http_status":200,"lens_schema":diagnostic}]}],"product")
        out=result["providers"][0]["http_trace"][0]["lens_schema"]
        self.assertEqual(out["related_cards"],1)
        self.assertNotIn("raw_secret",out)
        self.assertFalse(result["matches"])

    def test_only_scoped_visual_and_exact_cards_are_admitted(self):
        from tethys_evidence.lens import normalize
        from tethys_search.fetch_policy import FetchError
        stray=b'<a class="LBcIee" href="https://example.com/stray"><span class="Yt787">Not a result</span></a>'
        valid=b'<div class="vEWxFf RCxtQc my5z3d"><div><a class="LBcIee" href="https://example.com/real"><span class="Yt787">Real provider card</span></a></div></div>'
        exact=b'<a class="ngTNl" href="https://example.com/stray-exact"><span class="ZhosBf">Stray</span></a>'
        related=b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee Kg0xqe" href="https://example.com/related"><span class="Yt787">Related</span></a></div>'
        diag={}
        p=parse_page(stray+valid+stray+exact+related,diag)
        self.assertEqual(diag["outside_cards"],4)
        self.assertEqual(diag["known_cards"],1)
        self.assertEqual([x["source_url"] for x in normalize(p,"visual_similarity",True)["matches"]],["https://example.com/real"])
        with self.assertRaises(FetchError):
            normalize(parse_page(stray+exact+related),"visual_similarity",True)

    def test_nested_card_scopes_do_not_leak_after_close(self):
        diag={}
        p=parse_page(b'<div class="vEWxFf RCxtQc my5z3d"><div class="vEWxFf RCxtQc my5z3d"></div><a class="LBcIee" href="https://example.com/inside"><span class="Yt787">Inside</span></a></div><a class="LBcIee" href="https://example.com/outside"><span class="Yt787">Outside</span></a>',diag)
        self.assertEqual(len(p.rows),1)
        self.assertEqual(diag["outside_cards"],1)

    def test_void_element_cannot_open_result_card_scope(self):
        from tethys_evidence.lens import normalize
        from tethys_search.fetch_policy import FetchError
        raw=b'<img class="vEWxFf RCxtQc my5z3d YxbOwd"><a class="LBcIee" href="https://example.com/stray"><span class="Yt787">Not a result</span></a><a class="ngTNl" href="https://example.com/stray2"><span class="ZhosBf">Stray</span></a>'
        p=parse_page(raw)
        self.assertFalse(p.rows)
        with self.assertRaises(FetchError):
            normalize(p,"visual_similarity",True)

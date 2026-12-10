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

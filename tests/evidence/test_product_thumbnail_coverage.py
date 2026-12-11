import json
import unittest
from tethys_quality.thumbnail_coverage import classify,audit_results,audit_markup,MAX_ROWS

class CoverageTests(unittest.TestCase):
    def test_exact_native_thumbnail_selection_and_engine_overlap(self):
        rows={"results":[{"engines":["bing images"],"thumbnail_src":"https://example.org/thumb?fixture=secret","img_src":"https://example.org/image.png"},
                         {"engine":"google cse images","thumbnail_src":"","img_src":"//example.org/image.jpg"},
                         {"engines":["bing images","google cse images"],"thumbnail_src":"data:image/png;base64,abc","img_src":"https://127.0.0.1/p.png"},
                         {"title":"not image"}]}
        result=audit_results(rows)
        self.assertEqual(result["image_rows"],3)
        counts=result["coverage"]
        self.assertEqual(counts["all"]["effective_thumbnail"],{"query":1,"syntax_admitted":1,"inline_data":1})
        self.assertEqual(counts["all"]["img_src"],{"syntax_admitted":2,"destination_or_syntax_denied":1})
        self.assertEqual(sum(counts["bing images"]["effective_thumbnail"].values()),2)
        self.assertEqual(sum(counts["google cse images"]["effective_thumbnail"].values()),2)
        self.assertNotIn("secret",json.dumps(result))
        self.assertNotIn("example.org",json.dumps(result))
    def test_budget_and_invalid_input(self):
        self.assertTrue(audit_results({"results":[{"img_src":"https://example.org/a"}]*(MAX_ROWS+1)})["input_truncated"])
        with self.assertRaises(ValueError):
            audit_results({"results":None})
        for url,want in (("https://u:p@example.org/a","credentials"),("http://example.org/a","http"),
                         ("https://example.org/a#private","fragment"),("javascript:alert(1)","unsupported_scheme"),
                         ("https://example.org/a?","query"),("https://[::1]/a","destination_or_syntax_denied")):
            self.assertEqual(classify(url),want)
    def test_static_markup_distinguishes_automatic_and_deferred(self):
        result=audit_markup('<img src="https://example.org/private"><img src="/image?url=private&amp;h=x" data-src="//other.example.org/full"><a href="https://example.org/not-a-load">link</a><video poster="/static/p.png"></video><img srcset="a 1x, b 2x">')
        self.assertEqual(result["counts"],{"automatic_external":1,"automatic_native_proxy":1,"automatic_relative":1,"deferred_external":1,"srcset_requires_browser_review":1})
        self.assertNotIn("private",json.dumps(result))

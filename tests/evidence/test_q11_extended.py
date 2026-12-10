import json
import unittest
from tethys_quality.extended import settings,EXTENDED,OPTIONAL,memberships
from tethys_quality.policy import POOLS,production_settings
from tethys_quality.browser_audit import html_audit,har_audit

class ExtendedTests(unittest.TestCase):
    def test_candidate_does_not_change_q10(self):
        old=production_settings(["sepiasearch"])
        cfg=settings("a"*64)
        rows={r["name"]:r for r in cfg["engines"]}
        self.assertIn("crossref",rows)
        self.assertNotIn("crossref",{r["name"] for r in old["engines"]})
        self.assertFalse(rows["crossref"]["disabled"])
        self.assertTrue(rows["openalex"]["disabled"])
        self.assertTrue(rows["pypi"]["disabled"])
        self.assertEqual(rows["stackoverflow"]["categories"],["it","q&a","community"])
        self.assertFalse(cfg["server"]["image_proxy"])
        self.assertFalse(rows["sepiasearch"]["disabled"])
        self.assertEqual(set(cfg["use_default_settings"]["engines"]["keep_only"]),set(rows))
        config={"engines":[{"name":n,"enabled":not r["disabled"],"categories":r.get("categories",[])} for n,r in rows.items()]}
        self.assertTrue(memberships(config)["parity"])
    def test_html_distinguishes_links_and_lazy(self):
        r=html_audit(b'<a href="https://external.org/page">link</a><img src="https://external.org/a"><img data-src="//other.org/a" src="/placeholder"><link rel="preconnect" href="https://example.net"><iframe src="/local"></iframe>',"https://fixture.org/")
        self.assertEqual(r["external_counts"],{"lazy_img":1,"markup_img":1,"markup_link":1})
    def test_har_no_raw_sensitive_values(self):
        raw=json.dumps({"log":{"entries":[{"request":{"url":"https://external.org/a?secret=1","headers":[{"name":"cookie","value":"secret"}]},"_resourceType":"image"},
                    {"request":{"url":"https://fixture.org/"},"_resourceType":"document"},
                    {"request":{"url":"https://external.org/b"},"_resourceType":"script"}]}}).encode()
        r=har_audit(raw,"https://fixture.org/")
        self.assertEqual(r["external_requests"],2)
        self.assertEqual(r["external_origin_count"],1)
        self.assertNotIn("external.org",str(r))
        self.assertNotIn("secret",str(r))

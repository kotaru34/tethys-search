import unittest
from unittest.mock import patch,Mock
from tethys_remote.search_web import SearchWeb,VisualResultCache

class VisualCacheTests(unittest.TestCase):
    def setUp(self):
        with patch("tethys_remote.search_web.RemoteClient") as ctor:
            self.model,self.consent=Mock(),Mock()
            ctor.side_effect=[self.model,self.consent]
            self.tool=SearchWeb("10.0.0.1","ca","secret","secret")
        self.consent.add_attachment.return_value={"status":"ok","attachment_id":"img"}
        self.consent.grant_visual.return_value={"status":"ok","consent_id":"grant"}
        self.consent.remove_attachment.return_value={"status":"ok"}
        self.model.search_web.return_value={"status":"ok","result_kind":"visual_references","budget":{"remaining":4},
            "matches":[{"source_url":"https://example.org/art","title":"Artwork","match_type":"duplicate"}]}
        self.now=0
        self.tool.visual_cache=VisualResultCache(lambda:self.now)
        self.args={"operation":"reverse_image","mode":"duplicate"}
    def call(self,chat="c",user="u",data=b"image",allow=True,**changes):
        return self.tool.execute(self.args|changes,user=user,chat=chat,attachment=data,mime="image/jpeg",allow_upload=allow)
    def test_repeated_result_no_upload(self):
        self.call()
        r=self.call()
        self.assertTrue(r["cache_hit"])
        self.assertNotIn("budget",r)
        self.model.search_web.assert_called_once()
        self.consent.add_attachment.assert_called_once()
        self.consent.remove_attachment.assert_called_once()
    def test_scope_and_expiry_and_consent(self):
        self.call()
        self.assertEqual(self.call(allow=False)["status"],"blocked")
        self.call(chat="other")
        self.call(user="other")
        self.call(data=b"other")
        self.call(hint="new context")
        self.now=91
        self.call()
        self.assertEqual(self.model.search_web.call_count,6)
    def test_failure_not_cached(self):
        self.model.search_web.return_value={"status":"unavailable"}
        self.call();self.call()
        self.assertEqual(self.model.search_web.call_count,2)

import unittest
from unittest.mock import patch,Mock
from tethys_evidence.iqdb import parse_iqdb,iqdb
from tethys_evidence.visual_normalize import merge_visual
from tethys_search.fetch_policy import FetchError

HTML=b"""<html><title>Multi-service image search</title><div id="pages">
<div><table><tr><th>Your image</th></tr><tr><td><a href="//iqdb.org/private/temp">Your upload</a></td></tr></table></div>
<div><table><tr><th>Best match</th></tr><tr><td><a href="//danbooru.donmai.us/posts/123"><img src="/thumb"></a></td></tr>
<tr><td>Danbooru</td></tr><tr><td>1200 x 800</td></tr><tr><td>96.5% similarity</td></tr>
<tr><td><a href="https://example.org/redirect">unrelated</a></td></tr></table></div></div></html>"""
class IQDBTests(unittest.TestCase):
    def test_explicit_artwork_and_no_uploaded_reference(self):
        r=parse_iqdb(HTML)
        self.assertEqual(len(r["matches"]),1)
        self.assertEqual(r["matches"][0]["source_url"],"https://danbooru.donmai.us/posts/123")
        self.assertEqual(r["matches"][0]["provider_similarity_percent"],96.5)
        self.assertFalse(r["matches"][0]["identity_verified"])
        merged=merge_visual([r],"visual_similarity")
        self.assertEqual(merged["matches"][0]["evidence"][0]["provider_similarity_percent"],96.5)
    def test_no_result_vs_schema(self):
        self.assertEqual(parse_iqdb(b'<div id="pages"><div><table><tr><th>No relevant matches</th></tr></table></div></div>')["status"],"no_results")
        for raw in (b"<title>Verify you are human</title>",b"<html>Unrecognized</html>"):
            with self.assertRaises(FetchError):
                parse_iqdb(raw)
    def test_single_post_no_redirect_or_retry(self):
        with patch("tethys_evidence.visual_transport.exchange",return_value=(302,"https://other.example.org/","","")) as request:
            with self.assertRaisesRegex(FetchError,"provider_redirect_blocked"):
                iqdb(Mock(),b"jpeg","visual_similarity",[])
            request.assert_called_once()
            self.assertEqual(request.call_args.args[1:3],("https://iqdb.org/","POST"))

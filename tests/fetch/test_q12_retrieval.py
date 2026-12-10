import unittest
from unittest.mock import patch
from tethys_search.fetch_extract import extract
from tethys_search.fetch_job import fetch_job
from tethys_search.fetch_cache_policy import origin_ttl

class RetrievalTests(unittest.TestCase):
    def test_media_references_without_network(self):
        html=b"""<html><head><link rel="canonical" href="/canonical">
        <meta property="og:image" content="/cover.jpg"><meta name="twitter:image" content="/cover.jpg"></head>
        <main><img src="/photo.png" alt="Photo" srcset="/small.png 320w, /big.png 640w">
        <picture><source srcset="/other.webp 1x"><img data-src="/lazy.jpg"></picture>
        <img src="http://127.0.0.1/private"><img src="https://doubleclick.net/pixel.gif">
        <img src="data:image/png;base64,abc"></main></html>"""
        r=extract(html,"text/html","https://example.org/doc","standard","documentation")
        self.assertEqual(r["canonical_url"],"https://example.org/canonical")
        self.assertFalse(r["canonical_verified"])
        urls=[a["url"] for a in r["media_assets"]]
        self.assertEqual(len(urls),len(set(urls)))
        self.assertEqual(set(urls),{"https://example.org/"+x for x in ("cover.jpg","photo.png","small.png","big.png","other.webp","lazy.jpg")})
        self.assertTrue(all(not a["verified"] for a in r["media_assets"]))
    def test_long_snapshot_not_48k(self):
        html=("<html><main><h1>Intro</h1><p>"+"a"*60000+"</p><h2>Release history</h2><p>Late text</p></main></html>").encode()
        r=extract(html,"text/html","https://example.org/doc","standard","documentation",160000)
        self.assertGreater(len(r["markdown"]),48000)
        self.assertIn("Release history",r["markdown"])
        self.assertFalse(r["truncated"])
    def test_access_interstitial_not_bypassed(self):
        raw=b"<html><body>You signed in with another tab or window. Reload.</body></html>"
        r=extract(raw,"text/html","https://example.org/","standard")
        self.assertTrue(r["interstitial"])
        self.assertFalse(r["dynamic_candidate"])
        initial={"url":"https://example.org/","http_status":200,"redirects":0,
            "headers":{"content-type":"text/html"},"body":raw,"cache_ttl":120}
        with patch("tethys_search.fetch_job.request",return_value=initial),patch("tethys_search.fetch_job.render") as render:
            result=fetch_job({"url":"https://example.org/","profile":"standard"},"fixture")
            self.assertEqual(result["status"],"insufficient")
            self.assertEqual(result["error"],"access_interstitial")
            self.assertEqual(result["cache_ttl_seconds"],0)
            render.assert_not_called()
    def test_auto_shell_recovers_and_tracks_ttl(self):
        initial={"url":"https://example.org/","http_status":200,"redirects":0,"cache_ttl":100,
            "headers":{"content-type":"text/html"},"body":b"<div id='root'>Loading</div><script src='/app.js'></script>"}
        with patch("tethys_search.fetch_job.request",return_value=initial),patch("tethys_search.fetch_job.render",return_value=(
            b"<html><main><h1>Useful content</h1><p>A detailed description of the system.</p></main></html>",{"cache_ttl":25})) as render:
            result=fetch_job({"url":"https://example.org/","profile":"standard"},"fixture")
            self.assertEqual(result["status"],"ok")
            self.assertIn("Useful content",result["markdown"])
            self.assertEqual(result["cache_ttl_seconds"],25)
            render.assert_called_once()

class FreshnessTests(unittest.TestCase):
    def test_no_store_and_vary(self):
        for headers in ([("Cache-Control","no-store")],[("Cache-Control","max-age=300"),("Cache-Control","no-cache")],
                        [("Set-Cookie","secret")],[("Vary","Cookie")],[("Cache-Control","private")],[("Vary","*")],
                        [("Cache-Control","max-age=60"),("Cache-Control","max-age=90")]):
            self.assertEqual(origin_ttl(headers,"https://example.org/"),0)
    def test_bounded_age(self):
        self.assertEqual(origin_ttl([("Cache-Control","max-age=600"),("Age","5")],"https://example.org/"),120)
        self.assertEqual(origin_ttl([("Cache-Control","max-age=30"),("Age","25")],"https://example.org/"),5)
        self.assertEqual(origin_ttl([("Cache-Control","max-age=30"),("Age","40")],"https://example.org/"),0)
        self.assertEqual(origin_ttl([],"https://example.org/?token=x"),0)
        self.assertEqual(origin_ttl([],"https://example.org/doc"),120)

import base64
import hashlib
import unittest
from unittest.mock import patch,Mock
from tethys_evidence.lens import parse_page,normalize,result_location,lens,UPLOAD
from tethys_evidence.visual_transport import visual_upload,exchange
from tethys_search.fetch_policy import FetchError

VIS=b'<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="https://shop.example.org/item"><img src="https://gstatic.com/a"><span class="Yt787">Bottle model</span></a></div>'
EXACT=b'<div class="YxbOwd"><a class="ngTNl" href="https://site.example.org/photo"><div class="ZhosBf">Original photo</div></a></div>'
URL="https://www.google.com/search?vsrid=fixture"

class LensTests(unittest.TestCase):
    def test_visual_and_exact_not_conflated(self):
        page=parse_page(VIS+EXACT)
        r=normalize(page,"product",False)
        self.assertEqual(r["status"],"partial")
        self.assertEqual(r["matches"][0]["match_type"],"visual_similarity")
        self.assertFalse(r["matches"][0]["identity_verified"])
        self.assertEqual(normalize(page,"duplicate",True)["matches"][0]["source_url"],"https://site.example.org/photo")
        with self.assertRaises(FetchError):
            normalize(page,"duplicate",False)
    def test_unrelated_and_challenge_not_no_results(self):
        for raw in (b"<a href='https://foo.org'>Link</a>",b"<title>Before you continue to Google</title>",b"<title>Unusual traffic</title>"):
            with self.assertRaises(FetchError):
                normalize(parse_page(raw),"product")
    def test_only_provider_result_navigation(self):
        self.assertEqual(result_location(UPLOAD,URL),URL)
        for url in ("http://www.google.com/search?vsrid=x","https://www.google.com/search?q=visual+search",
                    "https://evil.org/search?vsrid=x","https://127.0.0.1/search?vsrid=x","https://www.google.com/other?vsrid=x",
                    "https://consent.google.com/m","https://www.google.com/sorry/index"):
            with self.assertRaises(FetchError):
                result_location(UPLOAD,url)
    def test_one_upload_and_tab_follow(self):
        html=b'<a href="/search?vsrid=fixture&amp;udm=37">Products</a>'+VIS
        trace=[]
        with patch("tethys_evidence.visual_transport.exchange",side_effect=[(303,URL,"",""),(200,"","text/html",html),(200,"","text/html",VIS)]) as req:
            r=lens(Mock(),b"jpeg","product",trace)
            self.assertEqual(r["matches"][0]["match_type"],"product")
            self.assertEqual([x.args[2] for x in req.call_args_list],["POST","GET","GET"])
            self.assertIn(b'name="encoded_image"',req.call_args_list[0].args[3])
    def test_no_repost_or_generic_text_fallback(self):
        with patch("tethys_evidence.visual_transport.exchange",return_value=(307,URL,"","")) as req:
            with self.assertRaises(FetchError):
                lens(Mock(),b"jpeg","product",[])
            req.assert_called_once()
    def test_lens_explicit_standard_and_digest(self):
        data=b"\xff\xd8test\xff\xd9"
        row={"operation":"visual_upload","provider":"google_lens","profile":"standard","consent":True,"mode":"product",
             "image_b64":base64.b64encode(data).decode(),"sha256":hashlib.sha256(data).hexdigest()}
        with patch("tethys_evidence.lens.lens",return_value={"status":"ok","matches":[]}) as fn:
            visual_upload(row,Mock())
            fn.assert_called_once()
        for change in ({"profile":"private"},{"consent":False},{"sha256":"wrong"}):
            with self.assertRaises(FetchError):
                visual_upload(row|change,Mock())

    def test_exact_card_title_outside_anchor_and_outbound_wrapper(self):
        raw=b'<div class="YxbOwd"><a class="ngTNl" href="/url?q=https%3A%2F%2Fsite.example.org%2Fphoto"><img src="x"></a><div class="ZhosBf">Original photo</div></div>'
        r=normalize(parse_page(raw),"duplicate",True)
        self.assertEqual(r["matches"][0]["source_url"],"https://site.example.org/photo")
        self.assertEqual(r["matches"][0]["title"],"Original photo")
    def test_generic_google_result_parameter_not_admitted(self):
        with self.assertRaises(FetchError):
            result_location(UPLOAD,"https://www.google.com/search?q=visual&ep=x")
        self.assertEqual(result_location(UPLOAD,"https://lens.google.com/search?p=opaque"),"https://lens.google.com/search?p=opaque")

    def test_structural_diagnostics_never_expose_page_values(self):
        from tethys_evidence.lens import safe_lens_schema
        raw=VIS+b'<script type="application/json">{"secret":"never-export"}</script><a href="/search?vsrid=opaque&amp;udm=37">Products</a>'
        d={}
        parse_page(raw,d)
        self.assertEqual(d["known_cards"],1)
        self.assertEqual(d["source_rows"],1)
        self.assertEqual(d["json_scripts"],1)
        self.assertEqual(d["tabs"],["product"])
        self.assertNotIn("never-export",repr(d))
        self.assertNotIn("shop.example",repr(d))
        self.assertEqual(safe_lens_schema({"anchors":True,"unknown":"secret","tabs":["opaque","duplicate"],"rows":-1}),{"tabs":["duplicate"]})

    def test_failed_result_retains_safe_schema(self):
        trace=[]
        def exchange_stub(*args,**kw):
            event={"method":args[2],"http_status":303 if args[2]=="POST" else 200}
            args[5].append(event)
            if args[2]=="POST":
                return 303,URL,"",b""
            return 200,"","text/html",b'<a href="https://example.org/private-token">Unrecognized card</a>'
        with patch("tethys_evidence.visual_transport.exchange",side_effect=exchange_stub):
            with self.assertRaises(FetchError):
                lens(Mock(),b"jpeg","product",trace)
        self.assertEqual(trace[-1]["lens_schema"]["anchors"],1)
        self.assertEqual(trace[-1]["lens_schema"]["known_cards"],0)
        self.assertNotIn("private-token",repr(trace))

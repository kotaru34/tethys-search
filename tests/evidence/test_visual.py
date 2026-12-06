import base64
import hashlib
import html
import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from tethys_search.fetch_transport import Transport
from tethys_search.fetch_policy import FetchError
from tethys_evidence.visual_normalize import yandex_results,bing_results,merge_visual
from tethys_evidence.visual_transport import visual_upload,exchange

DATA=b"\xff\xd8fixture\xff\xd9"
def req(provider="yandex_cbir",mode="product"):
    return {"operation":"visual_upload","provider":provider,"profile":"standard","consent":True,
            "image_b64":base64.b64encode(DATA).decode(),"sha256":hashlib.sha256(DATA).hexdigest(),"mode":mode}

def page(state):
    return ('<html><title>Images</title><div data-state="'+html.escape(json.dumps({"initialState":state}),quote=True)+'"></div></html>').encode()

YANDEX=page({"cbirPreview":{"imageWidth":500,"imageExpired":False},
             "cbirMarketProducts":{"products":[{"url":"https://shop.example.com/bottle?utm_source=x","title":"Wide mouth bottle"}]},
             "cbirSimilar":{"thumbs":[{"pageUrl":"https://other.example.com/blue-bottle","title":"Blue bottle"},
                                      {"url":"https://images.example.com/thumb.jpg","title":"Thumbnail only"}]},
             "cbirSites":{"sites":[{"url":"https://original.example.com/photo","title":"Original photograph"}]}})
BING={"tags":[{"actions":[{"actionType":"VisualSearch","data":{"value":[
    {"hostPageUrl":"https://shop.example.com/bottle","name":"Wide mouth bottle"}]}},
    {"actionType":"PagesIncluding","data":{"value":[{"hostPageUrl":"https://original.example.com/photo","name":"Source image"}]}}]}]}

class NormalizationTests(unittest.TestCase):
    def test_product_and_similar_not_exact(self):
        r=yandex_results(YANDEX,"product")
        self.assertEqual([x["match_type"] for x in r["matches"]],["product","visual_similarity"])
        self.assertTrue(all(not x["identity_verified"] for x in r["matches"]))
        self.assertEqual(r["unparsed_items"],1)
    def test_bing_mode_isolation(self):
        self.assertEqual(len(bing_results(BING,"product")["matches"]),1)
        self.assertEqual(bing_results(BING,"duplicate")["matches"][0]["match_type"],"duplicate")
    def test_expired_image(self):
        with self.assertRaisesRegex(FetchError,"provider_image_unavailable"):
            yandex_results(page({"cbirPreview":{"imageWidth":0},"cbirSimilar":{"thumbs":[]}}),"visual_similarity")
    def test_empty_vs_unknown(self):
        self.assertEqual(yandex_results(page({"cbirSimilar":{"thumbs":[]}}),"visual_similarity")["status"],"no_results")
        with self.assertRaisesRegex(FetchError,"visual_schema_changed"):
            yandex_results(page({"something":{}}),"product")
    def test_challenge_and_login(self):
        for body,reason in [(b"<title>Are you not a robot?</title>","provider_challenge"),
                            (b'<form action="https://passport.yandex.com/login"></form>',"provider_login_required")]:
            with self.assertRaisesRegex(FetchError,reason):
                yandex_results(body,"product")
    def test_merge_and_rank(self):
        r=merge_visual([yandex_results(YANDEX,"product"),bing_results(BING,"product")],"product","wide mouth bottle",10)
        self.assertEqual(len(r["matches"]),2)
        self.assertEqual(r["matches"][0]["source_url"],"https://shop.example.com/bottle")
        self.assertEqual(len(r["matches"][0]["evidence"]),2)
        self.assertFalse(r["identity_verified"])
        self.assertEqual(r["score_semantics"],"rank_heuristic_not_probability")
    def test_partial_not_fake_success(self):
        r=merge_visual([yandex_results(YANDEX,"product"),{"provider":"bing_visual","status":"unavailable","error":"provider_signature_required"}],"product")
        self.assertEqual(r["status"],"partial")
        r=merge_visual([{"provider":"bing_visual","status":"unavailable"}],"product")
        self.assertEqual(r["status"],"unavailable")
    def test_block_local_and_preserve_meaningful_query(self):
        p=page({"cbirMarketProducts":{"products":[{"url":"http://127.0.0.1/","title":"Bad"},
              {"url":"https://shop.example.com/?id=42&utm_source=abc","title":"Good"}]}})
        self.assertEqual(yandex_results(p,"product")["matches"][0]["source_url"],"https://shop.example.com/?id=42")

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):
        pass
    def do_GET(self):
        self.respond()
    def do_POST(self):
        self.respond()
    def respond(self):
        size=int(self.headers.get("Content-Length","0"))
        data=self.rfile.read(size) if size else b""
        self.server.requests.append((self.command,self.path,dict(self.headers),data))
        status,headers,body=self.server.replies.pop(0)
        self.send_response(status)
        for k,v in headers.items():
            self.send_header(k,v)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        if body:
            try:self.wfile.write(body)
            except OSError:pass

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.requests=[]
        self.server.replies=[]
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.t=Transport("standard","9.9.9.9")
        self.patch=patch.object(self.t,"connect",side_effect=lambda t:socket.create_connection(self.server.server_address,timeout=2))
        self.conn=self.patch.start()
    def tearDown(self):
        self.patch.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def test_yandex_post(self):
        self.server.replies=[(200,{"Content-Type":"text/html"},YANDEX)]
        r=visual_upload(req(),self.t)
        self.assertEqual(r["status"],"ok")
        method,path,headers,data=self.server.requests[0]
        self.assertEqual(method,"POST")
        self.assertEqual(headers["Host"],"yandex.com")
        self.assertIn(b'name="upfile"; filename="image.jpg"',data)
        self.assertIn(DATA,data)
        self.assertNotIn("Cookie",headers)
    def test_scoped_redirect_get_only(self):
        self.server.replies=[(302,{"Location":"/images/search?rpt=imageview&cbir_id=fixture"},b""),
                            (200,{"Content-Type":"text/html"},YANDEX)]
        self.assertEqual(visual_upload(req(),self.t)["status"],"ok")
        self.assertEqual([x[0] for x in self.server.requests],["POST","GET"])
        self.assertEqual(self.server.requests[1][3],b"")
    def test_cross_origin_redirect_denied(self):
        self.server.replies=[(302,{"Location":"https://other.example.com/images/search"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_blocked"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_no_repost_or_second_redirect(self):
        self.server.replies=[(307,{"Location":"/images/search?rpt=imageview"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_blocked"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_challenge_no_follow(self):
        self.server.replies=[(302,{"Location":"https://yandex.com/showcaptcha"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_challenge"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_bing_token_sequence(self):
        self.server.replies=[(200,{"Content-Type":"text/html"},b"<title>Images</title>bcid_abcdefgh1234"),
                            (200,{"Content-Type":"application/json"},json.dumps(BING).encode())]
        r=visual_upload(req("bing_visual"),self.t)
        self.assertEqual(r["matches"][0]["match_type"],"visual_similarity")
        self.assertIn(b"bcid_abcdefgh1234",self.server.requests[1][3])
        self.assertEqual(self.conn.call_count,2)
    def test_bing_signature_stop(self):
        self.server.replies=[(200,{"Content-Type":"text/html"},b"<title>Images</title>bcid_abcdefgh1234 imageSignature")]
        with self.assertRaisesRegex(FetchError,"provider_signature_required"):
            visual_upload(req("bing_visual"),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_invalid_requests_never_connect(self):
        for change in ({"consent":False},{"profile":"private"},{"provider":"google_lens"},{"sha256":"bad"},{"mode":"auto"},{"api_key":"secret"}):
            with self.assertRaises(FetchError):
                visual_upload(req()|change,self.t)
        self.conn.assert_not_called()
    def test_endpoint_scope(self):
        with self.assertRaisesRegex(FetchError,"visual_endpoint_blocked"):
            exchange(self.t,"https://yandex.com/unrelated","GET")
        self.conn.assert_not_called()

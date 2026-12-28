import base64
import hashlib
import json
import socket
import threading
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch
from tethys_search.fetch_transport import Transport
from tethys_search.fetch_policy import FetchError
from tethys_evidence.visual_normalize import bing_results,merge_visual,page_state,result_row,safe_schema
from tethys_evidence.visual_transport import visual_upload,exchange

DATA=b"\xff\xd8fixture\xff\xd9"
def req(provider="bing_visual",mode="product"):
    return {"operation":"visual_upload","provider":provider,"profile":"standard","consent":True,
            "image_b64":base64.b64encode(DATA).decode(),"sha256":hashlib.sha256(DATA).hexdigest(),"mode":mode}

TOKEN="bcid_abcdefgh1234"
BINGPAGE=("<title>Images</title>"+TOKEN).encode()
BING={"tags":[{"actions":[{"actionType":"VisualSearch","data":{"value":[
    {"hostPageUrl":"https://shop.example.com/bottle?utm_source=x","name":"Wide mouth bottle"}]}},
    {"actionType":"PagesIncluding","data":{"value":[{"hostPageUrl":"https://original.example.com/photo","name":"Source image"}]}}]}]}

def raw(provider,status="ok",matches=(),source_evidence=(),image_hints=(),**extra):
    return {"provider":provider,"status":status,"matches":list(matches),
            "source_evidence":list(source_evidence),"image_hints":list(image_hints)}|extra

def row(provider,kind,rank,url,title,description=""):
    r=result_row(provider,kind,rank,url,title,description)
    assert r is not None
    return r

class NormalizationTests(unittest.TestCase):
    def test_mode_isolation_and_tracking_stripping(self):
        r=bing_results(BING,"product")
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["matches"][0]["source_url"],"https://shop.example.com/bottle")
        self.assertEqual(bing_results(BING,"duplicate")["matches"][0]["match_type"],"duplicate")
        self.assertEqual(len(bing_results(BING,"visual_similarity")["matches"]),1)
    def test_rows_are_kept_as_the_provider_emitted_them(self):
        # No cross-section association exists: a title-only row stays a hint, and a
        # source page stays source evidence, never a visual match.
        result=merge_visual([raw("bing_visual","ok",
            [row("bing_visual","visual_similarity",1,"https://example.com/item","Candidate one"),
             row("bing_visual","visual_similarity",2,"https://example.com/other","Candidate two")],
            [row("bing_visual","duplicate",3,"https://source.example.com/page","Source page")]),
            raw("google_lens","ok",(),[],[{"provider":"google_lens","match_type":"visual_similarity",
                                          "provider_rank":1,"title":"Unlinked title only","identity_verified":False}])],
            "visual_similarity")
        self.assertEqual([x["source_url"] for x in result["matches"]],
                         ["https://example.com/item","https://example.com/other"])
        self.assertEqual([x["source_url"] for x in result["source_evidence"]],["https://source.example.com/page"])
        self.assertEqual(len(result["image_hints"]),1)
        self.assertNotIn("source_url",result["image_hints"][0])
        self.assertFalse(result["image_hints"][0]["identity_verified"])
    def test_page_gate_is_classified_without_provider_vocabulary(self):
        diagnostic={}
        with self.assertRaisesRegex(FetchError,"provider_login_required"):
            page_state(b'<form action="https://account.example.com/login"></form>',diagnostic)
        self.assertEqual(diagnostic["login"],True)
        self.assertEqual(diagnostic["challenge"],False)
        for body,reason in ((b'<title>Are you not a robot?</title>',"provider_challenge"),
                            (b'<title>Sign in</title>',"provider_login_required"),
                            (b'<form action="/consent"></form>',"provider_consent_required")):
            diagnostic={}
            with self.assertRaisesRegex(FetchError,reason):
                page_state(body,diagnostic)
            self.assertEqual(diagnostic["challenge"],reason=="provider_challenge")
    def test_schema_reports_counts_and_flags_only(self):
        safe=safe_schema({"body_bytes":100,"scripts":2,"forms":1,"challenge":False,"login":True,
                          "consent":False,"untrusted_private_key":{"secret":"private value"}})
        self.assertEqual(safe,{"body_bytes":100,"scripts":2,"forms":1,"challenge":False,"login":True,"consent":False})
        self.assertNotIn("private",json.dumps(safe))

class AssociationTests(unittest.TestCase):
    def test_ranking_uses_provider_rank_and_hint_coverage_only(self):
        # No association is inferred between provider sections; the evidence row keeps the
        # provider rank as the provider emitted it.
        title="Python programming language tutorial"
        result=merge_visual([raw("bing_visual","ok",[row("bing_visual","visual_similarity",1,"https://example.com/page",title)])],
                            "visual_similarity",title)
        self.assertEqual(len(result["matches"]),1)
        self.assertEqual(result["matches"][0]["evidence"][0],{"provider":"bing_visual","rank":1,"match_type":"visual_similarity"})
        self.assertNotIn("association_quality",result["matches"][0])
    def test_iqdb_similarity_is_reported_as_provider_score_not_identity(self):
        r=raw("iqdb","ok",[row("iqdb","visual_similarity",1,"https://artwork.example.com/post",
                               "Fixture title",description="96.5%")])
        r["matches"][0]["provider_similarity_percent"]=96.5
        result=merge_visual([r],"visual_similarity")
        self.assertEqual(result["matches"][0]["evidence"][0]["provider_similarity_percent"],96.5)
        self.assertFalse(result["identity_verified"])
        self.assertEqual(result["score_semantics"],"rank_heuristic_not_probability")
    def test_partial_and_unavailable_are_not_fake_success(self):
        result=merge_visual([raw("bing_visual","ok",[row("bing_visual","visual_similarity",1,"https://example.com/a","Title one")]),
                             raw("google_lens","unavailable",error="provider_signature_required")],"product")
        self.assertEqual(result["status"],"partial")
        result=merge_visual([raw("google_lens","unavailable")],"product")
        self.assertEqual(result["status"],"unavailable")
    def test_merge_retains_only_safe_trace_fields(self):
        r=merge_visual([raw("bing_visual","unavailable",error="provider_redirect_blocked",
                            http_trace=[{"method":"POST","http_status":302,"redirect_origin":"other_origin",
                                        "redirect_path":"other","duplicate_headers":["location","private-token"],
                                        "location":"https://example.com/?secret=1"}])],"product")
        e=r["providers"][0]["http_trace"][0]
        self.assertEqual(e,{"method":"POST","http_status":302,"redirect_origin":"other_origin",
                            "redirect_path":"other","duplicate_headers":["location"]})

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
        for k,v in (headers.items() if isinstance(headers,dict) else headers):
            self.send_header(k,v)
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        if body:
            try:self.wfile.write(body)
            except OSError:pass

def answer(extra):
    # Provider page hop, then the knowledge answer for the same image.
    return list(extra)+[(200,{"Content-Type":"application/json"},json.dumps(BING).encode())]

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
    def test_upload_shape_multipart_and_no_cookie(self):
        self.server.replies=answer([(200,{"Content-Type":"text/html"},BINGPAGE)])
        r=visual_upload(req(),self.t)
        method,path,headers,data=self.server.requests[0]
        self.assertEqual(method,"POST")
        self.assertEqual(headers["Host"],"www.bing.com")
        self.assertIn("view=detailv2",path)
        self.assertIn(b'name="imageBin"',data)
        self.assertIn(base64.b64encode(DATA),data)
        self.assertNotIn("Cookie",headers)
    def test_scoped_redirect_get_only(self):
        self.server.replies=[(302,{"Location":"/images/search?insightsToken="+TOKEN},b""),
                            (200,{"Content-Type":"text/html"},BINGPAGE)]+answer([])
        self.assertEqual(visual_upload(req(),self.t)["status"],"ok")
        self.assertEqual([x[0] for x in self.server.requests],["POST","GET","POST"])
        self.assertEqual(self.server.requests[1][3],b"")
    def test_two_scoped_get_redirects(self):
        self.server.replies=[(302,{"Location":"/images/search?insightsToken="+TOKEN},b""),
                            (303,{"Location":"/images/search?insightsToken="+TOKEN+"2"},b""),
                            (200,{"Content-Type":"text/html"},BINGPAGE)]+answer([])
        r=visual_upload(req(),self.t)
        self.assertEqual(r["status"],"ok")
        self.assertEqual([x[0] for x in self.server.requests],["POST","GET","GET","POST"])
        self.assertEqual([x["http_status"] for x in r["http_trace"]],[302,303,200,200])
        self.assertNotIn("abcdefgh1234",json.dumps(r["http_trace"][:3]))
    def test_redirect_loop_and_limit(self):
        # A location equal to the request URL is the same page again: a loop, no second call.
        self.server.replies=[(302,{"Location":"/images/search?view=detailv2&iss=sbiupload"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_loop"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
        self.server.replies=[(302,{"Location":"/images/search?insightsToken=a"},b""),
                             (302,{"Location":"/images/search?insightsToken=b"},b""),
                             (302,{"Location":"/images/search?insightsToken=c"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_budget"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,4)
    def test_unconsumed_redirect_body_headers(self):
        self.server.replies=[(302,[("Location","/images/search?insightsToken="+TOKEN),
                                   ("Content-Type","text/html"),("Content-Type","text/plain")],b"")]
        self.server.replies=[(302,[("Location","/images/search?insightsToken="+TOKEN),
                                   ("Content-Type","text/html"),("Content-Type","text/plain")],b""),
                            (200,{"Content-Type":"text/html"},BINGPAGE)]+answer([])
        r=visual_upload(req(),self.t)
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["http_trace"][0]["duplicate_headers"],["content-type"])
    def test_duplicate_location_always_denied(self):
        self.server.replies=[(302,[("Location","/images/search?insightsToken="+TOKEN),
                                   ("Location","/images/search?insightsToken=second")],b"")]
        with self.assertRaisesRegex(FetchError,"ambiguous_header") as error:
            visual_upload(req(),self.t)
        self.assertEqual(error.exception.visual_trace[0]["duplicate_headers"],["location"])
        self.assertEqual(self.conn.call_count,1)
    def test_equivalent_duplicate_mime_accepted(self):
        self.server.replies=[(200,[("Content-Type","text/html"),("Content-Type",'Text/HTML; charset="UTF-8"')],BINGPAGE)]+answer([])
        result=visual_upload(req(),self.t)
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["http_trace"][0]["content_types"],["text/html","text/html"])
        self.assertTrue(result["http_trace"][0]["content_type_normalized"])
    def test_conflicting_mime_and_charset_denied(self):
        for other in ("application/json","text/html; charset=windows-1251","text/html, text/html","text/html; boundary=x"):
            self.server.replies=[(200,[("Content-Type","text/html"),("Content-Type",other)],BINGPAGE)]
            with self.assertRaisesRegex(FetchError,"ambiguous_header") as error:
                visual_upload(req(),self.t)
            self.assertEqual(error.exception.visual_trace[0]["duplicate_headers"],["content-type"])
    def test_duplicate_framing_still_denied(self):
        self.server.replies=[(200,[("Content-Type","text/html"),("Content-Length",str(len(BINGPAGE)))],BINGPAGE)]
        with self.assertRaisesRegex(FetchError,"ambiguous_header"):
            visual_upload(req(),self.t)
    def test_consent_redirect_not_visited(self):
        self.server.replies=[(302,{"Location":"https://consent.example.com/path?token=secret"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_consent_required") as error:
            visual_upload(req(),self.t)
        self.assertEqual(error.exception.visual_trace[0]["redirect_path"],"consent")
        self.assertNotIn("secret",json.dumps(error.exception.visual_trace))
        self.assertEqual(self.conn.call_count,1)
    def test_cross_origin_redirect_denied(self):
        self.server.replies=[(302,{"Location":"https://other.example.com/images/search"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_blocked"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_no_repost_or_second_redirect(self):
        self.server.replies=[(307,{"Location":"/images/search?insightsToken="+TOKEN},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_blocked"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_challenge_no_follow(self):
        self.server.replies=[(302,{"Location":"https://www.bing.com/showcaptcha"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_challenge"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_removed_provider_is_not_reached(self):
        with self.assertRaisesRegex(FetchError,"provider_not_admitted"):
            visual_upload(req("yandex_cbir"),self.t)
        self.conn.assert_not_called()
    def test_invalid_requests_never_connect(self):
        for change in ({"consent":False},{"profile":"private"},{"provider":"unknown"},{"sha256":"bad"},{"mode":"auto"},{"api_key":"secret"}):
            with self.assertRaises(FetchError):
                visual_upload(req()|change,self.t)
        self.conn.assert_not_called()
    def test_endpoint_scope(self):
        with self.assertRaisesRegex(FetchError,"visual_endpoint_blocked"):
            exchange(self.t,"https://www.bing.com/unrelated","GET")
        self.conn.assert_not_called()

if __name__=="__main__":
    unittest.main()

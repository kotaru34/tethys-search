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
from tethys_evidence.visual_normalize import yandex_results,bing_results,merge_visual,safe_schema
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
    def test_live_shape_source_evidence_and_unlinked_titles(self):
        diagnostic={}
        body=page({"cbirPreview":{"imageWidth":500,"imageExpired":False},
                   "cbirMarketProducts":{"products":[],"relatedProducts":[]},
                   "cbirSimilar":{"thumbs":[{"title":"Nalgene wide mouth bottle","image":{"url":"https://images.example.com/photo.jpg"}},
                                           {"title":"Nalgene wide mouth bottle"}]},
                   "cbirSites":{"sites":[{"url":"https://example.com/photo","title":"Nalgene outdoors"}]},
                   "cbirSitesList":{"sites":[{"url":"https://example.com/photo","title":"Nalgene outdoors"}]}})
        raw=yandex_results(body,"product",diagnostic)
        self.assertEqual(raw["status"],"partial")
        self.assertEqual(raw["matches"],[])
        self.assertEqual(raw["direct_product_count"],0)
        self.assertEqual(raw["similar_count"],2)
        self.assertEqual(raw["source_count"],1)
        self.assertEqual(safe_schema(diagnostic)["sections"]["cbirSimilar"]["thumbs"]["nested_fields"],{"image":["url"]})
        result=merge_visual([raw],"product")
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["matches"],[])
        self.assertEqual(len(result["source_evidence"]),1)
        self.assertEqual(result["source_evidence"][0]["match_type"],"duplicate")
        self.assertEqual(len(result["image_hints"]),1)
        self.assertNotIn("source_url",result["image_hints"][0])
        self.assertFalse(result["image_hints"][0]["identity_verified"])
    def test_live_exact_title_links_page_without_claiming_product(self):
        title="Nalgene Tritan Wide Mouth 32 oz Water Bottle eBay"
        body=page({"cbirMarketProducts":{"products":[]},
                   "cbirSimilar":{"thumbs":[{"title":title,"imageUrl":"https://images.example.com/candidate.jpg"}]},
                   "cbirSites":{"sites":[{"title":title,"url":"https://www.ebay.com/itm/123?_trkparms=tracking&_trksid=tracking&var=5"}]}})
        raw=yandex_results(body,"product")
        self.assertEqual(raw["direct_product_count"],0)
        self.assertEqual(raw["linked_visual_count"],1)
        result=merge_visual([raw],"product")
        row=result["matches"][0]
        self.assertEqual(row["source_url"],"https://www.ebay.com/itm/123?var=5")
        self.assertEqual(row["match_type"],"visual_similarity")
        self.assertEqual(row["evidence"][0]["link_basis"],"title_exact")
        self.assertEqual(row["evidence"][0]["source_rank"],1)
        self.assertFalse(row["identity_verified"])
    def test_exact_image_url_links_different_titles(self):
        body=page({"cbirSimilar":{"thumbs":[{"title":"Visual candidate","imageUrl":"https://images.example.com/bottle.jpg?id=1"}]},
                   "cbirSites":{"sites":[{"title":"Different title","url":"https://example.com/item",
                                         "originalImage":{"url":"https://images.example.com/bottle.jpg?id=1"}},
                                        {"title":"Wrong image","url":"https://example.com/other",
                                         "originalImage":{"url":"https://images.example.com/bottle.jpg?id=2"}}]}})
        row=merge_visual([yandex_results(body,"product")],"product")["matches"][0]
        self.assertEqual(row["source_url"],"https://example.com/item")
        self.assertEqual(row["evidence"][0]["link_basis"],"image_url_exact")
    def test_ambiguous_title_and_conflicting_image_not_linked(self):
        title="Nalgene Tritan Wide Mouth"
        for sites in ([{"title":title,"url":"https://example.com/a"},{"title":title,"url":"https://example.com/b"}],
                      [{"title":title,"url":"https://example.com/a"},
                       {"title":"Another water bottle","url":"https://example.com/b","originalImage":"https://images.example.com/image.jpg"}]):
            raw=yandex_results(page({"cbirSimilar":{"thumbs":[{"title":title,"imageUrl":"https://images.example.com/image.jpg"}]},
                                     "cbirSites":{"sites":sites}}),"product")
            self.assertEqual(raw["matches"],[])
            self.assertEqual(len(raw["image_hints"]),1)
    def test_both_keys_disambiguate_and_keep_source_rank(self):
        title="Nalgene Tritan Wide Mouth"
        body=page({"cbirSimilar":{"thumbs":[{"title":title,"imageUrl":"https://images.example.com/image.jpg"}]},
                   "cbirSites":{"sites":[{"title":title,"url":"https://example.com/a"},
                                        {"title":title,"url":"https://example.com/b","thumb":{"url":"https://images.example.com/image.jpg"}}]}})
        row=merge_visual([yandex_results(body,"product")],"product")["matches"][0]
        self.assertEqual(row["source_url"],"https://example.com/b")
        self.assertEqual(row["evidence"][0]["link_basis"],"image_url_and_title_exact")
        self.assertEqual(row["evidence"][0]["source_rank"],2)
    def test_title_association_does_not_use_truncated_prefix(self):
        prefix="water bottle wide mouth "*20
        raw=yandex_results(page({"cbirSimilar":{"thumbs":[{"title":prefix+"one"}]},
                                 "cbirSites":{"sites":[{"title":prefix+"two","url":"https://example.com/a"}]}}),"product")
        self.assertEqual(raw["matches"],[])
    def test_nested_similar_page_and_image_rejection(self):
        body=page({"cbirSimilar":{"thumbs":[
            {"title":"Candidate","snippet":{"url":"https://shop.example.com/bottle"}},
            {"title":"Image only","source":{"url":"https://example.com/photo.jpg"}},
            {"title":"Provider wrapper","pageUrl":"https://yandex.com/clck/opaque"}]}})
        result=merge_visual([yandex_results(body,"product")],"product")
        self.assertEqual([x["source_url"] for x in result["matches"]],["https://shop.example.com/bottle"])
        self.assertEqual(len(result["image_hints"]),2)
    def test_no_fake_product_if_only_source_evidence(self):
        raw=yandex_results(page({"cbirSites":{"sites":[{"url":"https://example.com/photo","title":"Source"}]}}),"product")
        result=merge_visual([raw],"product")
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["matches"],[])
        self.assertEqual(len(result["source_evidence"]),1)
    def test_bing_mode_isolation(self):
        self.assertEqual(len(bing_results(BING,"product")["matches"]),1)
        self.assertEqual(bing_results(BING,"duplicate")["matches"][0]["match_type"],"duplicate")
    def test_schema_counts_without_values(self):
        diagnostic={}
        body=page({"cbirPreview":{"imageWidth":500,"imageExpired":False},
                   "cbirMarketProducts":{"products":[{"url":"https://example.com/secret-token","title":"private title"}]},
                   "cbirOcr":{"plainText":"private OCR","hasText":True},
                   "untrusted_private_key":{"secret":"private value"}})
        self.assertEqual(yandex_results(body,"product",diagnostic)["status"],"ok")
        safe=safe_schema(diagnostic)
        self.assertEqual(safe["state_objects"],1)
        self.assertEqual(safe["sections"]["cbirMarketProducts"]["products"],{"kind":"list","count":1,"row_fields":["url","title"]})
        self.assertNotIn("private",json.dumps(safe))
        self.assertNotIn("secret",json.dumps(safe))
    def test_schema_missing_and_challenge_diagnostics(self):
        for body,error in ((b'<html><script>opaque</script></html>',"visual_schema_changed"),
                           (b'<title>Are you not a robot?</title>',"provider_challenge")):
            diagnostic={}
            with self.assertRaisesRegex(FetchError,error):
                yandex_results(body,"product",diagnostic)
            self.assertEqual(diagnostic["state_objects"],0)
            self.assertEqual(diagnostic["challenge"],error=="provider_challenge")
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
    def test_merge_retains_only_safe_trace_fields(self):
        r=merge_visual([{"provider":"bing_visual","status":"unavailable","error":"provider_redirect_blocked",
                         "http_trace":[{"method":"POST","http_status":302,"redirect_origin":"other_origin",
                         "redirect_path":"other","duplicate_headers":["location","private-token"],
                         "location":"https://example.com/?secret=1"}]}],"product")
        e=r["providers"][0]["http_trace"][0]
        self.assertEqual(e,{"method":"POST","http_status":302,"redirect_origin":"other_origin",
                            "redirect_path":"other","duplicate_headers":["location"]})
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
        for k,v in (headers.items() if isinstance(headers,dict) else headers):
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
        self.assertEqual(r["status"],"partial")
        method,path,headers,data=self.server.requests[0]
        self.assertEqual(method,"POST")
        self.assertEqual(headers["Host"],"yandex.com")
        self.assertIn("cbir_page=products",path)
        self.assertEqual(r["http_trace"][0]["page_schema"]["state_objects"],1)
        self.assertIn(b'name="upfile"; filename="image.jpg"',data)
        self.assertIn(DATA,data)
        self.assertNotIn("Cookie",headers)
    def test_scoped_redirect_get_only(self):
        self.server.replies=[(302,{"Location":"/images/search?rpt=imageview&cbir_id=fixture"},b""),
                            (200,{"Content-Type":"text/html"},YANDEX)]
        self.assertEqual(visual_upload(req(),self.t)["status"],"partial")
        self.assertEqual([x[0] for x in self.server.requests],["POST","GET"])
        self.assertEqual(self.server.requests[1][3],b"")
    def test_two_scoped_get_redirects(self):
        self.server.replies=[(302,{"Location":"/images/search?rpt=imageview&cbir_id=fixture1"},b""),
                            (303,{"Location":"/images/search?rpt=imageview&cbir_id=fixture2"},b""),
                            (200,{"Content-Type":"text/html"},YANDEX)]
        r=visual_upload(req(),self.t)
        self.assertEqual(r["status"],"partial")
        self.assertEqual([x[0] for x in self.server.requests],["POST","GET","GET"])
        self.assertEqual([x["http_status"] for x in r["http_trace"]],[302,303,200])
        self.assertNotIn("fixture1",json.dumps(r["http_trace"]))
    def test_redirect_loop_and_limit(self):
        self.server.replies=[(302,{"Location":"/images/search?rpt=imageview&cbir_page=products"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_loop"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,1)
        self.server.replies=[(302,{"Location":"/images/search?cbir_id=a"},b""),
                             (302,{"Location":"/images/search?cbir_id=b"},b""),
                             (302,{"Location":"/images/search?cbir_id=c"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_budget"):
            visual_upload(req(),self.t)
        self.assertEqual(self.conn.call_count,4)
    def test_unconsumed_redirect_body_headers(self):
        self.server.replies=[(302,[("Location","/images/search?cbir_id=fixture"),
                                   ("Content-Type","text/html"),("Content-Type","text/plain")],b""),
                             (200,{"Content-Type":"text/html"},YANDEX)]
        r=visual_upload(req(),self.t)
        self.assertEqual(r["status"],"partial")
        self.assertEqual(r["http_trace"][0]["duplicate_headers"],["content-type"])
    def test_duplicate_location_always_denied(self):
        self.server.replies=[(302,[("Location","/images/search?cbir_id=first"),("Location","/images/search?cbir_id=second")],b"")]
        with self.assertRaisesRegex(FetchError,"ambiguous_header") as error:
            visual_upload(req(),self.t)
        self.assertEqual(error.exception.visual_trace[0]["duplicate_headers"],["location"])
        self.assertEqual(self.conn.call_count,1)
    def test_equivalent_duplicate_mime_accepted(self):
        self.server.replies=[(200,[("Content-Type","text/html"),("Content-Type",'Text/HTML; charset="UTF-8"')],YANDEX)]
        result=visual_upload(req(),self.t)
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["http_trace"][0]["content_types"],["text/html","text/html"])
        self.assertTrue(result["http_trace"][0]["content_type_normalized"])
    def test_conflicting_mime_and_charset_denied(self):
        for other in ("application/json","text/html; charset=windows-1251","text/html, text/html","text/html; boundary=x"):
            self.server.replies=[(200,[("Content-Type","text/html"),("Content-Type",other)],YANDEX)]
            with self.assertRaisesRegex(FetchError,"ambiguous_header") as error:
                visual_upload(req(),self.t)
            self.assertEqual(error.exception.visual_trace[0]["duplicate_headers"],["content-type"])
    def test_duplicate_framing_still_denied(self):
        self.server.replies=[(200,[("Content-Type","text/html"),("Content-Length",str(len(YANDEX)))],YANDEX)]
        with self.assertRaisesRegex(FetchError,"ambiguous_header"):
            visual_upload(req(),self.t)
    def test_bing_documented_detail_route_get_only(self):
        self.server.replies=[(302,{"Location":"/images/search?insightsToken=bcid_abcdefgh1234"},b""),
                            (302,{"Location":"/images/detail/search?insightsToken=bcid_abcdefgh1234"},b""),
                            (200,{"Content-Type":"text/html"},b"<title>Images</title>bcid_abcdefgh1234"),
                            (200,{"Content-Type":"application/json"},json.dumps(BING).encode())]
        result=visual_upload(req("bing_visual"),self.t)
        self.assertEqual(result["status"],"ok")
        self.assertEqual([x[0] for x in self.server.requests],["POST","GET","GET","POST"])
        self.assertEqual(result["http_trace"][1]["redirect_path"],"images_detail_search")
        with self.assertRaisesRegex(FetchError,"visual_endpoint_blocked"):
            exchange(self.t,"https://www.bing.com/images/detail/search","POST",b"fixture")
        self.assertEqual(self.conn.call_count,4)
    def test_unknown_bing_route_redacts_segments(self):
        self.server.replies=[(302,{"Location":"/images/async/secret-abc?token=private"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_redirect_blocked") as error:
            visual_upload(req("bing_visual"),self.t)
        self.assertEqual(error.exception.visual_trace[0]["redirect_route_shape"],"/images/async/[redacted]")
        self.assertNotIn("secret",json.dumps(error.exception.visual_trace))
        self.assertNotIn("private",json.dumps(error.exception.visual_trace))
        self.assertEqual(self.conn.call_count,1)
    def test_consent_redirect_not_visited(self):
        self.server.replies=[(302,{"Location":"https://consent.example.com/path?token=secret"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_consent_required") as error:
            visual_upload(req("bing_visual"),self.t)
        self.assertEqual(error.exception.visual_trace[0]["redirect_path"],"consent")
        self.assertNotIn("secret",json.dumps(error.exception.visual_trace))
        self.assertEqual(self.conn.call_count,1)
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
    def test_bing_text_fallback_is_not_visual_result(self):
        self.server.replies=[(302,{"Location":"/images/search?insightsToken=bcid_abcdefgh1234"},b""),
                            (302,{"Location":"/search?q=visual+search&opaque=secret"},b"")]
        with self.assertRaisesRegex(FetchError,"provider_text_search_redirect") as error:
            visual_upload(req("bing_visual"),self.t)
        trace=error.exception.visual_trace
        self.assertEqual(trace[-1]["search_redirect_kind"],"visual_search_text")
        self.assertEqual(self.conn.call_count,2)
        self.assertNotIn("secret",json.dumps(trace))
        result=merge_visual([{"provider":"bing_visual","status":"unavailable","error":"provider_text_search_redirect","http_trace":trace}],"product")
        self.assertEqual(result["providers"][0]["http_trace"][-1]["redirect_path"],"text_search")
    def test_bing_signature_stop(self):
        self.server.replies=[(200,{"Content-Type":"text/html"},b"<title>Images</title>bcid_abcdefgh1234 imageSignature")]
        with self.assertRaisesRegex(FetchError,"provider_signature_required"):
            visual_upload(req("bing_visual"),self.t)
        self.assertEqual(self.conn.call_count,1)
    def test_invalid_requests_never_connect(self):
        for change in ({"consent":False},{"profile":"private"},{"provider":"unknown"},{"sha256":"bad"},{"mode":"auto"},{"api_key":"secret"}):
            with self.assertRaises(FetchError):
                visual_upload(req()|change,self.t)
        self.conn.assert_not_called()
    def test_endpoint_scope(self):
        with self.assertRaisesRegex(FetchError,"visual_endpoint_blocked"):
            exchange(self.t,"https://yandex.com/unrelated","GET")
        self.conn.assert_not_called()

class AssociationQualityTests(unittest.TestCase):
    def test_title_only_not_promoted_by_hint_or_provider_rank(self):
        title="Python programming language tutorial"
        items=[{"title":title,"imageUrl":"https://images.example.com/unmatched.jpg"}]
        items.extend({"title":"Unlinked fixture "+str(i)} for i in range(50))
        items.append({"title":"Actual image reference","pageUrl":"https://source.example.com/image-page"})
        raw=yandex_results(page({"cbirSimilar":{"thumbs":items},
                                  "cbirSites":{"sites":[{"url":"https://source.example.com/tutorial","title":title}]}}),"visual_similarity")
        result=merge_visual([raw],"visual_similarity",title,2)
        self.assertEqual(result["matches"][0]["source_url"],"https://source.example.com/image-page")
        self.assertEqual(result["matches"][0]["association_quality"],"provider_page_reference")
        self.assertEqual(len(result["matches"]),1)
        self.assertEqual(result["contextual_leads"][0]["association_quality"],"title_only_association")
        self.assertEqual(result["title_only_association_count"],1)
        self.assertFalse(any(x["identity_verified"] for x in result["matches"]))

    def test_title_only_result_is_partial_and_retains_source_url(self):
        title="Example programming language tutorial"
        raw=yandex_results(page({"cbirSimilar":{"thumbs":[{"title":title}]},
                                  "cbirSites":{"sites":[{"url":"https://source.example.com/tutorial","title":title}]}}),"visual_similarity")
        result=merge_visual([raw],"visual_similarity")
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["matches"][0]["association_quality"],"title_only_association")
        self.assertEqual(result["matches"][0]["source_url"],"https://source.example.com/tutorial")
        self.assertEqual(result["source_evidence"][0]["match_type"],"duplicate")

    def test_stronger_same_provider_association_wins(self):
        source="https://source.example.com/page"
        title="Fixture full title here"
        raw=yandex_results(page({"cbirSimilar":{"thumbs":[{"title":title},
                                {"title":"Different candidate title","imageUrl":"https://images.example.com/a.jpg"}]},
                                "cbirSites":{"sites":[{"url":source,"title":title,"originalImage":{"url":"https://images.example.com/a.jpg"}}]}}),"visual_similarity")
        result=merge_visual([raw],"visual_similarity")
        self.assertEqual(len(result["matches"]),1)
        self.assertEqual(result["matches"][0]["association_quality"],"image_url_association")
        self.assertEqual(result["matches"][0]["evidence"][0]["link_basis"],"image_url_exact")

    def test_yandex_source_sections_reject_provider_wrappers_and_image_files(self):
        raw=yandex_results(page({"cbirSites":{"sites":[{"url":"https://yandex.com/clck/opaque","title":"Wrapper"},
                               {"url":"https://sub.avatars.mds.yandex.net/item","title":"CDN"},
                               {"url":"https://source.example.com/photo.jpg","title":"File"},
                               {"url":"https://source.example.com/page","title":"Page"}]}}),"duplicate")
        self.assertEqual([x["source_url"] for x in raw["matches"]],["https://source.example.com/page"])

    def test_yandex_market_source_not_rejected_as_wrapper(self):
        raw=yandex_results(page({"cbirMarketProducts":{"products":[{"url":"https://market.yandex.ru/product--fixture/123","title":"Fixture"}]}}),"product")
        self.assertEqual(raw["matches"][0]["source_url"],"https://market.yandex.ru/product--fixture/123")

    def test_existing_native_compactor_does_not_promote_contextual_lead(self):
        from tethys_remote.quality import compact
        title="Python programming language tutorial"
        raw=yandex_results(page({"cbirSimilar":{"thumbs":[{"title":title},{"title":"Another image","pageUrl":"https://source.example.com/image"}]},
                                  "cbirSites":{"sites":[{"url":"https://source.example.com/tutorial","title":title}]}}),"visual_similarity")
        result=merge_visual([raw],"visual_similarity",title,3)|{"result_kind":"visual_references"}
        out=compact(result,{"operation":"reverse_image","mode":"visual_similarity","hint":title},3)
        self.assertEqual(out["contextual_leads"][0]["source_url"],"https://source.example.com/tutorial")
        self.assertNotIn("https://source.example.com/tutorial",[x["source_url"] for x in out["matches"]])

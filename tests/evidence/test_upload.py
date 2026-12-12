import base64
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import socket
import os
import threading
import unittest
from unittest.mock import patch
from tethys_evidence.upload import upload,prepare,tineye_results,fetch_public_image,MAX_REPLY,worker_transport
from tethys_search.fetch_transport import Transport,Reply
from tethys_search.fetch_policy import FetchError

# Transport tests don't decode images; sanitized JPEG is a separately tested
# trusted operator output. This marker-only fixture never leaves loopback.
DATA=b"\xff\xd8fixture\xff\xd9"
def req(provider="trace.moe",key=None):
    return {"provider":provider,"profile":"standard","consent":True,
            "image_b64":base64.b64encode(DATA).decode(),"sha256":hashlib.sha256(DATA).hexdigest(),
            "api_key":key}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):
        pass
    def do_POST(self):
        body=self.rfile.read(int(self.headers["Content-Length"]))
        self.server.observed.append((self.path,dict(self.headers),body))
        status=self.server.status
        payload=self.server.payload
        self.send_response(status)
        if status==302:
            self.send_header("Location","https://unrelated.example.com/upload")
        self.send_header("Content-Type",self.server.mime)
        self.send_header("Content-Length",str(len(payload)))
        self.end_headers()
        if status!=302:
            try:
                self.wfile.write(payload)
            except (OSError,ConnectionError):
                pass

class UploadTests(unittest.TestCase):
    def setUp(self):
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.observed=[]
        self.server.status=200
        self.server.mime="application/json"
        self.server.payload=json.dumps({"error":"","result":[{"anilist":7,"similarity":0.97,"episode":1}]}).encode()
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.t=Transport("standard","9.9.9.9")
        self.patch=patch.object(self.t,"connect",side_effect=lambda t:socket.create_connection(self.server.server_address,timeout=2))
        self.connect=self.patch.start()
    def tearDown(self):
        self.patch.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def test_trace_post(self):
        r=upload(req(),self.t)
        self.assertEqual(r["status"],"ok")
        self.assertEqual(r["matches"][0]["anilist_id"],7)
        path,headers,body=self.server.observed[0]
        self.assertEqual(path,"/search?anilistInfo")
        self.assertEqual(headers["Host"],"api.trace.moe")
        self.assertEqual(headers["Content-Type"],"image/jpeg")
        self.assertEqual(body,DATA)
        self.assertEqual(self.connect.call_args.args[0].host,"api.trace.moe")
        self.assertEqual(self.connect.call_count,1)
    def test_profile_bound_trace_post(self):
        for role,proxy in (("private",None),("tor",["198.19.240.13",9050])):
            row=req()|{"profile":role}
            transport=worker_transport({"request":row,"dns":"9.9.9.9","extra":[],"profile":role,"tor_proxy":proxy,"namespace_inode":os.stat("/proc/self/ns/net").st_ino},set())
            self.assertEqual(transport.profile,role)
            self.assertEqual(transport.tor_proxy,proxy)
            with patch.object(transport,"connect",side_effect=lambda t:socket.create_connection(self.server.server_address,timeout=2)) as connect:
                self.assertEqual(upload(row,transport)["status"],"ok")
                self.assertEqual(connect.call_args.args[0].host,"api.trace.moe")
                with self.assertRaises(FetchError):
                    upload(req(),transport)
                connect.assert_called_once()
            self.assertEqual(self.server.observed[-1][2],DATA)
    def test_profile_worker_envelope(self):
        row={"request":req()|{"profile":"tor"},"dns":"9.9.9.9","extra":[],"profile":"tor","tor_proxy":["198.19.240.13",9050],"namespace_inode":os.stat("/proc/self/ns/net").st_ino}
        for bad in (row|{"tor_proxy":None},row|{"tor_proxy":["127.0.0.1",9050]},
                    row|{"tor_proxy":["8.8.8.8",9050]},row|{"tor_proxy":["198.19.240.13",80]},
                    row|{"request":req()},row|{"profile":"private"},row|{"namespace_inode":-1},
                    row|{"request":req("tineye","key")|{"profile":"tor"}}):
            with self.assertRaises(FetchError):
                worker_transport(bad,set())
    def test_profile_image_retrieval(self):
        for role in ("private","tor"):
            transport=Transport(role,"9.9.9.9",tor_proxy=["198.19.240.13",9050] if role=="tor" else None)
            with patch.object(transport,"get",return_value=Reply("https://example.com/image.jpg",200,{"content-type":"image/jpeg"},DATA)) as get:
                r=fetch_public_image({"operation":"fetch_public_image","url":"https://example.com/image.jpg"},transport)
                self.assertEqual(r["status"],"ok")
                self.assertEqual(get.call_args.kwargs,{"follow":False,"limit":2*1024*1024})
    def test_tineye_post_and_normalization(self):
        self.server.payload=json.dumps({"code":200,"results":{"matches":[{"score":95,
            "backlinks":[{"backlink":"https://example.com/source"},{"backlink":"http://127.0.0.1/"}]}]}}).encode()
        r=upload(req("tineye","fixture-key"),self.t)
        self.assertEqual(r["matches"],[{"provider":"tineye","source_url":"https://example.com/source","score":95}])
        path,headers,body=self.server.observed[0]
        self.assertEqual(path,"/rest/search/")
        self.assertEqual(headers["Host"],"api.tineye.com")
        self.assertEqual(headers["x-api-key"],"fixture-key")
        self.assertIn(b'name="image_upload"; filename="image.jpg"',body)
        self.assertIn(DATA,body)
        self.assertNotIn("fixture-key",json.dumps(r))
    def test_refuses_redirect_and_no_retry(self):
        self.server.status=302
        self.assertEqual(upload(req(),self.t)["error"],"provider_redirect")
        self.assertEqual(self.connect.call_count,1)
    def test_rate_limit_no_retry(self):
        self.server.status=429
        self.assertEqual(upload(req(),self.t)["status"],"rate_limited")
        self.assertEqual(self.connect.call_count,1)
    def test_wrong_content_type(self):
        self.server.mime="text/html"
        with self.assertRaisesRegex(FetchError,"provider_content_type"):
            upload(req(),self.t)
    def test_oversize_response(self):
        self.server.payload=b"x"*(MAX_REPLY+1)
        with self.assertRaisesRegex(FetchError,"body_budget"):
            upload(req(),self.t)
    def test_rejects_bad_request_before_connect(self):
        for changed in ({"consent":False},{"profile":"private"},{"profile":"tor"},
                        {"provider":"other"},{"sha256":"bad"},{"api_key":"unexpected"},
                        {"image_b64":"!!!"},{"url":"https://example.com/"}):
            with self.subTest(changed=changed),self.assertRaises(FetchError):
                upload(req()|changed,self.t)
        self.connect.assert_not_called()
    def test_key_required(self):
        for k in (None,"","a\r\nb"):
            with self.assertRaises(FetchError):
                prepare(req("tineye",k))
    def test_fetch_public_image_no_redirects(self):
        with patch.object(self.t,"get",return_value=Reply("https://example.com/image.jpg",200,{"content-type":"image/jpeg"},DATA)) as get:
            r=fetch_public_image({"operation":"fetch_public_image","url":"https://example.com/image.jpg"},self.t)
        self.assertEqual(base64.b64decode(r["data_b64"]),DATA)
        self.assertEqual(get.call_args.kwargs,{"follow":False,"limit":2*1024*1024})
    def test_fetch_public_image_rejects_private_and_signed(self):
        with patch.object(self.t,"get") as get:
            for url in ("http://example.com/a","https://127.0.0.1/a","https://example.com/a?secret=x","https://user@example.com/a"):
                with self.assertRaises(FetchError):
                    fetch_public_image({"operation":"fetch_public_image","url":url},self.t)
            get.assert_not_called()
    def test_fetch_public_image_rejects_html(self):
        with patch.object(self.t,"get",return_value=Reply("https://example.com/image.jpg",200,{"content-type":"text/html"},b"error")):
            self.assertEqual(fetch_public_image({"operation":"fetch_public_image","url":"https://example.com/image.jpg"},self.t),
                             {"status":"unavailable","error":"image_content_type","http_status":200})
    def test_fetch_public_image_reports_status_without_body(self):
        for code in (403,404,429,503):
            with patch.object(self.t,"get",return_value=Reply("https://example.com/image.jpg",code,{"content-type":"text/html"},b"private error body")):
                self.assertEqual(fetch_public_image({"operation":"fetch_public_image","url":"https://example.com/image.jpg"},self.t),
                                 {"status":"unavailable","error":"image_http_status","http_status":code})
    def test_no_results(self):
        self.server.payload=b'{"error":"","result":[]}'
        self.assertEqual(upload(req(),self.t)["status"],"no_results")

if __name__=="__main__":
    unittest.main()

import base64
import gzip
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import ipaddress
import json
import socket
import threading
import unittest
from unittest.mock import patch

from tethys_search import fetch_policy as policy
from tethys_search import fetch_filters as filters
from tethys_search import fetch_snapshot as snapshot
from tethys_search import fetch_transport as transport
from tethys_search import fetch_extract as extract
from tethys_search import fetch_job as job

E=policy.FetchError
ONION=base64.b32encode(b"x"*32+hashlib.sha3_256(b".onion checksum"+b"x"*32+b"\x03").digest()[:2]+b"\x03").decode().lower()+".onion"

class PolicyTests(unittest.TestCase):
    def test_strict_invalid_url(self):
        for url in ("file:///etc/passwd","ftp://example.com/","http://localhost/","http://127.0.0.1/",
                    "http://169.254.169.254/","http://10.0.0.1/","http://100.64.0.1/",
                    "http://[::1]/","http://[::ffff:8.8.8.8]/","http://2130706433/",
                    "http://0177.0.0.1/","http://0x7f000001/","http://127.1/",
                    "http://%31%32%37.0.0.1/","http://example.com@127.0.0.1/",
                    "http://example.com:8080/","https://example.com:80/",
                    "http://example.com\\@evil.com/","http://example.com/\n","https://router.home.arpa/",
                    "http://a.local/","http://intranet/","http://224.0.0.1/"):
            with self.subTest(url=url),self.assertRaises(E):
                policy.target(url,"standard")
    def test_normalization(self):
        t=policy.target("https://BÜCHER.de:443/пошук?q=тест#x","private")
        self.assertEqual(t.host,"xn--bcher-kva.de")
        self.assertNotIn("#",t.url)
        self.assertIn("%D0",t.path)
    def test_mixed_dns_rejected(self):
        with self.assertRaises(E):
            policy.checked_answers(["8.8.8.8","127.0.0.1"])
        with self.assertRaises(E):
            policy.checked_answers(["8.8.8.8","1.1.1.1"],(ipaddress.IPv4Network("1.1.1.0/24"),))
        self.assertEqual(policy.checked_answers(["8.8.8.8","8.8.8.8"]),("8.8.8.8",))
    def test_onion_checksum_and_scope(self):
        self.assertTrue(policy.target("http://"+ONION,"tor").onion)
        for profile in ("standard","private"):
            with self.assertRaises(E):
                policy.target("http://"+ONION,profile)
        with self.assertRaises(E):
            policy.target("http://"+"a"*56+".onion","tor")
        with self.assertRaises(E):
            policy.redirect(policy.target("http://"+ONION,"tor"),"https://example.com/","tor")
    def test_redirect_revalidation(self):
        t=policy.target("https://example.com/a","standard")
        self.assertEqual(policy.redirect(t,"/b","standard").url,"https://example.com/b")
        for url in ("http://example.com/","https://127.0.0.1/","//169.254.169.254/","file:///etc/passwd"):
            with self.assertRaises(E):
                policy.redirect(t,url,"standard")
    def test_guard_scope(self):
        rules=policy.network_guard(1234,"eth0","9.9.9.9")
        self.assertIn("meta skuid 1234",rules)
        self.assertIn("fib daddr type local",rules)
        self.assertIn("meta nfproto ipv6",rules)
        self.assertNotIn("flush ruleset",rules)

class FilterTests(unittest.TestCase):
    def test_domain_boundary_and_exception(self):
        self.assertEqual(filters.blocked("https://x.doubleclick.net/a"),"tracker_domain")
        self.assertIsNone(filters.blocked("https://doubleclick.net.example.com/a"))
        self.assertIsNone(filters.blocked("https://doubleclick.net/a",allow=("doubleclick.net",)))
        self.assertEqual(filters.blocked("https://x.doubleclick.net/a",allow=("doubleclick.net",)),"tracker_domain")
        self.assertEqual(filters.blocked("https://example.com/logo","image",enabled=False),"media_budget")
    def test_snapshot_only_plain_domains(self):
        self.assertEqual(snapshot.domains(b"! comment\n||ads.test.com^\n||x.example.com^$third-party\n@@||a.com^\n||1.2.3.4^\n||bad..com^\n"),{"ads.test.com"})
    def test_invalid_exception_rejected(self):
        for values in ("x",["https://example.com"],["localhost"],[None]):
            with self.subTest(values=values),self.assertRaises(E):
                filters.validate_allow(values)

class HTTPFixture(BaseHTTPRequestHandler):
    def log_message(self,*a):
        pass
    def do_GET(self):
        if self.path=="/redir":
            self.send_response(302);self.send_header("Location","http://127.0.0.1/");self.end_headers();return
        if self.path=="/loop":
            self.send_response(302);self.send_header("Location","/loop");self.end_headers();return
        if self.path=="/resource":
            self.send_response(302);self.send_header("Location","/ok");self.end_headers();return
        if self.path=="/bomb":
            b=gzip.compress(b"x"*(transport.MAX_BODY+1));enc="gzip"
        elif self.path=="/gzip":
            b=gzip.compress(b"compressed text");enc="gzip"
        elif self.path=="/badgzip":
            b=b"invalid";enc="gzip"
        else:
            b=b"hello";enc="identity"
        self.send_response(200);self.send_header("Content-Type","text/plain")
        self.send_header("Content-Encoding",enc);self.send_header("Content-Length",str(len(b)))
        self.send_header("Set-Cookie","private=secret");self.end_headers()
        self.wfile.write(b)

class TransportTests(unittest.TestCase):
    def setUp(self):
        self.server=ThreadingHTTPServer(("127.0.0.1",0),HTTPFixture)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.t=transport.Transport("standard","9.9.9.9")
        self.connect=patch.object(self.t,"connect",side_effect=lambda t:socket.create_connection(self.server.server_address,timeout=2))
        self.mock=self.connect.start()
    def tearDown(self):
        self.connect.stop();self.server.shutdown();self.server.server_close();self.thread.join()
    def test_real_http_body_and_cookie_strip(self):
        r=self.t.get("http://example.com/ok")
        self.assertEqual(r.body,b"hello");self.assertNotIn("set-cookie",r.headers)
    def test_gzip_and_bomb(self):
        self.assertEqual(self.t.get("http://example.com/gzip").body,b"compressed text")
        with self.assertRaisesRegex(E,"body_budget"):
            self.t.get("http://example.com/bomb")
        with self.assertRaisesRegex(E,"invalid_compression"):
            self.t.get("http://example.com/badgzip")
    def test_redirect_blocks_before_second_connect(self):
        with self.assertRaisesRegex(E,"destination_blocked"):
            self.t.get("http://example.com/redir")
        self.assertEqual(self.mock.call_count,1)
    def test_redirect_loop_and_resource_redirect(self):
        with self.assertRaisesRegex(E,"redirect_loop"):
            self.t.get("http://example.com/loop")
        with self.assertRaisesRegex(E,"subresource_redirect_blocked"):
            self.t.get("http://example.com/resource",resource="script",follow=False)
    def test_filter_before_connection(self):
        with self.assertRaisesRegex(E,"tracker_domain"):
            self.t.get("https://doubleclick.net/a")
        self.mock.assert_not_called()
    def test_pinned_connect_no_implicit_dns(self):
        t=transport.Transport("standard","9.9.9.9")
        with patch.object(t,"resolve",return_value="8.8.8.8"),patch.object(transport,"ipv4_socket") as connect:
            t.connect(policy.target("http://example.com","standard"))
            self.assertEqual(connect.call_args.args[:2],("8.8.8.8",80))
    def test_tor_remote_resolve_then_pinned_connect(self):
        t=transport.Transport("tor",None,tor_proxy=("198.19.240.13",9050))
        with patch.object(transport,"socks_request") as s,patch.object(transport,"ipv4_socket") as direct:
            from unittest.mock import MagicMock
            s.side_effect=[(MagicMock(),"8.8.8.8"),(MagicMock(),"0.0.0.0")]
            t.connect(policy.target("http://example.com","tor"))
            self.assertEqual(s.call_args_list[0].args[2:5],(0xf0,"example.com",0))
            self.assertEqual(s.call_args_list[1].args[2:5],(1,"8.8.8.8",80))
            direct.assert_not_called()
    def test_tor_rejects_resolved_private_ip(self):
        t=transport.Transport("tor",None,tor_proxy=("198.19.240.13",9050))
        with patch.object(transport,"socks_request") as s:
            from unittest.mock import MagicMock
            s.return_value=(MagicMock(),"127.0.0.1")
            with self.assertRaisesRegex(E,"destination_blocked"):
                t.connect(policy.target("http://example.com","tor"))
            self.assertEqual(s.call_count,1)

class ExtractTests(unittest.TestCase):
    def test_documentation_preserves_structure(self):
        raw=b"<html><title>Docs</title><nav>MENU</nav><main><h1>API</h1><p>Text <a href='/ref'>ref</a>.</p><pre>print(42)</pre><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table><script>secret()</script></main></html>"
        r=extract.extract(raw,"text/html","https://example.com/","standard","documentation")
        self.assertIn("# API",r["markdown"]);self.assertIn("print(42)",r["markdown"])
        self.assertIn("| A | B |",r["markdown"]);self.assertIn("https://example.com/ref",r["markdown"])
        self.assertNotIn("MENU",r["markdown"]);self.assertNotIn("secret()",r["markdown"])
    def test_trafilatura_article(self):
        raw=("<html><title>Article</title><article><h1>Scientific report</h1><p>"+
             ("Researchers published a detailed report on the behavior of network systems. "*20)+
             "</p></article></html>").encode()
        r=extract.extract(raw,"text/html","https://example.com/","standard","article")
        self.assertTrue(r["markdown"]);self.assertEqual(r["method"],"trafilatura")
    def test_bounded_plain_text(self):
        r=extract.extract(b"a"*2000,"text/plain","https://example.com/","standard","full",1000)
        self.assertTrue(r["truncated"]);self.assertEqual(len(r["markdown"]),1000)
    def test_json(self):
        r=extract.extract(b'{"x":1}',"application/json","https://example.com/","standard")
        self.assertEqual(json.loads(r["markdown"]),{"x":1})
    def test_job_does_not_render_http_denial(self):
        with patch.object(job,"request",return_value={"url":"https://example.com/","http_status":403,"redirects":0,
                  "headers":{},"body":b""}),patch.object(job,"render") as render:
            r=job.fetch_job({"url":"https://example.com/","profile":"standard"},"fixture")
            self.assertEqual(r["status"],"blocked");render.assert_not_called()
    def test_explicit_render_fails_closed(self):
        with patch.object(job,"request",return_value={"url":"https://example.com/","http_status":200,"redirects":0,
                  "headers":{"content-type":"text/html"},"body":b"<html><p>Hello</p></html>"}),patch.object(job,"render",side_effect=E("chromium_sandbox_unverified")):
            r=job.fetch_job({"url":"https://example.com/","profile":"standard","mode":"rendered"},"fixture")
            self.assertEqual(r["status"],"unavailable");self.assertNotIn("markdown",r)

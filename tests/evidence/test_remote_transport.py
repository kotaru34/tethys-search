import importlib.util
import json
from pathlib import Path
import socket
import ssl
import threading
import unittest
from unittest.mock import Mock,patch

from tethys_remote.http_bridge import handle
from tethys_remote.ingress import extend_config,BASE_TAIL
from tethys_remote.client import RemoteClient

ROOT=Path(__file__).resolve().parents[2]
SPEC=importlib.util.spec_from_file_location("c003_config",ROOT/"scripts/c003_config.py")
config=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(config)
ROW={"action":"execute","user":"fixture_user","chat":"fixture_chat",
     "request":{"operation":"search","profile":"standard","query":"FreeBSD"}}

def http_request(row=ROW,path="/v1/tool",method="POST",extra=b"",content_type=b"application/json"):
    body=json.dumps(row).encode()
    return (method.encode()+b" "+path.encode()+b" HTTP/1.1\r\nHost: fixture\r\nContent-Type: "+content_type+
            b"\r\nContent-Length: "+str(len(body)).encode()+b"\r\n"+extra+b"\r\n"+body)

class BridgeTests(unittest.TestCase):
    def run_request(self,raw,role="model",uid=None):
        import os
        backend=Mock(return_value={"status":"ok","results":[]})
        a,b=socket.socketpair()
        def server():
            with a:
                handle(a,role,os.getuid() if uid is None else uid,backend)
        t=threading.Thread(target=server)
        t.start()
        with b:
            b.settimeout(3)
            try:
                b.sendall(raw)
                b.shutdown(socket.SHUT_WR)
            except BrokenPipeError:
                pass
            data=bytearray()
            while True:
                try:
                    part=b.recv(4096)
                except ConnectionResetError:
                    break
                if not part:
                    break
                data.extend(part)
        t.join(3)
        self.assertFalse(t.is_alive())
        header,body=bytes(data).split(b"\r\n\r\n",1)
        return int(header.split()[1]),json.loads(body),backend
    def test_allowed_exact_envelope(self):
        status,body,backend=self.run_request(http_request())
        self.assertEqual(status,200)
        self.assertEqual(body["status"],"ok")
        backend.assert_called_once_with(ROW)
    def test_role_boundaries(self):
        for role,row,path in (("model",ROW|{"action":"attachment_grant"},"/v1/tool"),
                              ("consent",ROW,"/v1/consent"),
                              ("consent",ROW|{"action":"attachment_add"},"/v1/tool")):
            status,_,backend=self.run_request(http_request(row,path),role)
            self.assertIn(status,(403,404))
            backend.assert_not_called()
    def test_consent_exact_route(self):
        row=ROW|{"action":"attachment_remove","request":{"profile":"standard","attachment_id":"img_fixture"}}
        status,_,backend=self.run_request(http_request(row,"/v1/consent"),"consent")
        self.assertEqual(status,200)
        backend.assert_called_once_with(row)
    def test_invalid_framing_never_reaches_backend(self):
        base=http_request()
        for raw in (http_request(extra=b"Transfer-Encoding: chunked\r\n"),
                    http_request(extra=b"Content-Length: 1\r\n"),
                    http_request(extra=b"Authorization: Basic secret\r\n"),
                    http_request(extra=b"Cookie: secret\r\n"),
                    http_request(path="/v1/tool?q=secret"),
                    http_request(method="GET"),
                    http_request(content_type=b"text/plain"),
                    http_request(ROW|{"user":"bad/identity"}),
                    base.replace(b"Content-Length:",b"X-Length:"),
                    base+b"x",
                    b"POST /v1/tool HTTP/1.1\r\nContent-Type: application/json\r\nContent-Length: 999999\r\n\r\n"):
            status,_,backend=self.run_request(raw)
            self.assertGreaterEqual(status,400)
            backend.assert_not_called()
    def test_peer_denied(self):
        import os
        status,_,backend=self.run_request(http_request(),uid=os.getuid()+1)
        self.assertEqual(status,403)
        backend.assert_not_called()

class IngressTests(unittest.TestCase):
    def test_only_ai_server_extended(self):
        base=config.nginx_config("10.0.0.10","10.0.0.11","family.example.org","10.0.0.12")
        candidate=extend_config(base,base,"10.0.0.10")
        self.assertEqual(candidate[:len(base)-len(BASE_TAIL)],base[:-len(BASE_TAIL)])
        self.assertTrue(candidate.endswith(BASE_TAIL))
        self.assertIn("auth_basic_user_file /etc/tethys-c008-remote/model.htpasswd;",candidate)
        self.assertIn("auth_basic_user_file /etc/tethys-c008-remote/consent.htpasswd;",candidate)
        self.assertIn("proxy_pass http://unix:/run/tethys-c008-remote/model.sock:;",candidate)
        self.assertIn("proxy_pass http://unix:/run/tethys-c008-remote/consent.sock:;",candidate)
        self.assertEqual(candidate.count("listen "),base.count("listen "))
        self.assertEqual(candidate.count("allow 10.0.0.12;"),1)
        for actual,expected in ((base+"\n",base),(candidate,base),("wrong","wrong")):
            with self.assertRaises(ValueError):
                extend_config(actual,expected,"10.0.0.10")

class ClientTests(unittest.TestCase):
    def test_tls_verified_and_role_restrictions(self):
        with patch("tethys_remote.client.ssl.create_default_context",return_value=ssl.create_default_context()) as ctx:
            c=RemoteClient("10.0.0.10","ca.pem","model","x"*40)
            ctx.assert_called_once_with(cafile="ca.pem")
            self.assertTrue(c.context.check_hostname)
            with self.assertRaises(ValueError):
                c.add_attachment("user","chat","image/jpeg",b"x")
            with self.assertRaises(ValueError):
                RemoteClient("8.8.8.8","ca.pem","model","x"*40)
    def test_redirect_not_followed(self):
        with patch("tethys_remote.client.ssl.create_default_context",return_value=ssl.create_default_context()),patch("tethys_remote.client.http.client.HTTPSConnection") as ctor:
            conn=ctor.return_value
            conn.getresponse.return_value.status=302
            c=RemoteClient("10.0.0.10","ca.pem","model","x"*40)
            r=c.search_web("user","chat",ROW["request"])
            self.assertEqual(r["http_status"],302)
            self.assertEqual(ctor.call_count,1)
            self.assertEqual(conn.request.call_count,1)
            self.assertEqual(conn.request.call_args.args,("POST","/v1/tool"))
            self.assertEqual(conn.request.call_args.kwargs["headers"]["Content-Type"],"application/json")
            self.assertNotIn("x"*40,str(r))

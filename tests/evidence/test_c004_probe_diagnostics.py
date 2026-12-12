import errno
import io
import json
from pathlib import Path
import ssl
import subprocess as sp
import sys
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import MagicMock,Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c004_external_observe as ext
import c004_config as cfg

class ProbeDiagnosticsTests(unittest.TestCase):
    def fixture(self):
        return SimpleNamespace(c4rt=Mock(),c4cfg=cfg)
    def proc(self,code=0,body=b""):
        return sp.CompletedProcess([],code,body,b"private stderr")
    def test_interpreter_and_response(self):
        c=self.fixture()
        c.c4rt.call.side_effect=[self.proc(body=b"/opt/venv/bin/python3.13\n"),
            self.proc(body=b'{"state":"response","reason":"http_response","value":"1.1.1.1"}')]
        row=ext.container_diagnostic(c,"private","1.1.1.1","private")
        self.assertEqual(row["state"],"expected_exit")
        self.assertEqual(row["reason"],"public_ipv4_response")
        self.assertNotIn("1.1.1.1",json.dumps(row))
    def test_rejected_interpreter_and_local_timeout(self):
        c=self.fixture()
        c.c4rt.call.return_value=self.proc(body=b"/tmp/not-python")
        self.assertEqual(ext.container_diagnostic(c,"private","1.1.1.1","private")["reason"],"interpreter_path_rejected")
        c.c4rt.call.side_effect=sp.TimeoutExpired("private",10)
        row=ext.container_diagnostic(c,"private","1.1.1.1","private")
        self.assertEqual(row["state"],"probe_unavailable")
        self.assertEqual(row["reason"],"interpreter_discovery_timeout")
    def test_metadata_invalid_ip_is_not_transport_failure(self):
        c=self.fixture()
        c.c4rt.call.side_effect=[self.proc(body=b"/usr/bin/python3"),
            self.proc(body=b'{"state":"response","reason":"http_response","value":"::1"}')]
        row=ext.container_diagnostic(c,"private","1.1.1.1","private")
        self.assertEqual(row["state"],"invalid_response")
        self.assertEqual(row["reason"],"exit_validation_failed")
    def test_control_cannot_claim_exit(self):
        c=self.fixture()
        c.c4rt.call.side_effect=[self.proc(body=b"/usr/bin/python3"),
            self.proc(body=b'{"state":"response","reason":"http_response","rfc_marker":true}')]
        row=ext.container_diagnostic(c,"private","1.1.1.1","private",control=True)
        self.assertEqual(row["state"],"page_observed")
        self.assertIn("rfc2606",ext.RFC_PROBE)
        self.assertNotIn("api.ipify.org",ext.RFC_PROBE)
    def test_tor_diagnostics(self):
        c=self.fixture()
        for code,state,reason in ((60,"probe_unavailable","tls_certificate"),(97,"proxy_failed","socks_handshake"),
                                  (28,"transport_failed","network_timeout"),(22,"http_error_received","http_error")):
            c.c4rt.curl_ns.return_value=self.proc(code)
            row=ext.tor_diagnostic(c)
            self.assertEqual((row["state"],row["reason"],row["exit_code"]),(state,reason,code))
        c.c4rt.curl_ns.return_value=self.proc(body=b'{"IsTor":true,"IP":"1.1.1.1"}')
        self.assertEqual(ext.tor_diagnostic(c)["state"],"tor_verified")
        c.c4rt.curl_ns.return_value=self.proc(body=b'{"IsTor":"yes","IP":"1.1.1.1"}')
        self.assertEqual(ext.tor_diagnostic(c)["state"],"invalid_response")
    def test_actual_embedded_code_closed_reason(self):
        import urllib.error
        for reason,want in ((ssl.SSLCertVerificationError("private"),"tls_certificate"),
                            (OSError(errno.ENETUNREACH,"private"),"network_connection")):
            opener=Mock()
            opener.open.side_effect=urllib.error.URLError(reason)
            stream=io.StringIO()
            with patch("urllib.request.build_opener",return_value=opener),redirect_stdout(stream):
                exec(ext.EXIT_PROBE,{})
            self.assertEqual(json.loads(stream.getvalue())["reason"],want)
            self.assertNotIn("private",stream.getvalue())
        opener=MagicMock()
        response=opener.open.return_value.__enter__.return_value
        response.read.return_value=b"RFC 2606"
        stream=io.StringIO()
        with patch("urllib.request.build_opener",return_value=opener),redirect_stdout(stream):
            exec(ext.RFC_PROBE,{})
        self.assertTrue(json.loads(stream.getvalue())["rfc_marker"])

if __name__=="__main__":
    unittest.main()

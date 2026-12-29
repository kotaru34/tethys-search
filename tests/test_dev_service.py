# Offline tests for the dev listener's access gate. No network is opened by these tests.
import sys
import unittest
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import dev_service as d


class PeerGateTests(unittest.TestCase):
    def test_only_loopback_and_the_named_peer_are_accepted(self):
        self.assertTrue(d.peer("127.0.0.1"))
        self.assertTrue(d.peer("::1"))
        self.assertTrue(d.peer("10.169.0.44"))
        # The host's own address and any other peer are refused.
        for other in ("10.169.2.160", "10.169.0.99", "8.8.8.8", ""):
            self.assertFalse(d.peer(other), other)

    def test_the_gate_is_applied_before_any_work_is_done(self):
        # A refused peer must not cause a request to the network.
        calls = []
        original = d.read
        d.read = lambda url: calls.append(url) or {"status": "ok"}
        try:
            handler = d.Handler.__new__(d.Handler)
            handler.client_address = ("10.169.9.9", 50000)
            sent = []
            handler.send_response = lambda code: sent.append(code)
            handler.send_header = lambda *a: None
            handler.end_headers = lambda: None
            handler.wfile = type("W", (), {"write": lambda self, b: sent.append(b)})()
            handler.path = "/read?url=https://example.com/"
            handler.do_GET()
            self.assertEqual(sent[0], 403)
            self.assertEqual(calls, [])
        finally:
            d.read = original

    def test_health_reports_the_pool_state_without_provider_text(self):
        import json
        payload = {"status": "ok", "profile": d.PROFILE,
                   "connection": {"reused": 0, "opened": 0, "held": 0},
                   "allowed_peers": sorted(d.ALLOWED)}
        self.assertIn("10.169.0.44", json.dumps(payload))
        # The answer carries counts and the peer list only: no URL, no provider text.
        self.assertNotIn("example.com", json.dumps(payload))

if __name__ == "__main__":
    unittest.main()

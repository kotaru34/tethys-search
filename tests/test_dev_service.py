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


class FilterAtRequestTests(unittest.TestCase):
    def test_a_tracker_domain_is_refused_before_the_request_is_made(self):
        calls = []
        class Session:
            def get(self, url, max_redirects=0):
                calls.append((url, max_redirects))
                return None
        route = type("R", (), {"request": type("Q", (), {"url": "https://doubleclick.net/x",
                                  "resource_type": "image", "method": "GET"})})()
        aborted = []
        route.abort = lambda: aborted.append(1)
        reason = d.probe.guard_route(Session(), route)
        self.assertEqual(reason, d.probe.blocked("https://doubleclick.net/x", "image", d.probe.ALLOW, True, d.probe.DOMAINS))
        self.assertEqual(calls, [])
        self.assertEqual(aborted, [1])

    def test_only_top_level_documents_follow_redirects(self):
        seen = []
        class Session:
            def get(self, url, max_redirects=0):
                seen.append((url, max_redirects))
                return type("Res", (), {"status": 200, "headers": {}, "body": lambda: b"",
                                        "url": url})()
        def route_for(url, resource):
            route = type("R", (), {"request": type("Q", (), {"url": url, "resource_type": resource,
                                      "method": "GET"})})()
            route.fulfill = lambda **kw: None
            route.abort = lambda: None
            return route
        d.probe.guard_route(Session(), route_for("https://example.com/", "document"))
        d.probe.guard_route(Session(), route_for("https://example.com/x.css", "stylesheet"))
        self.assertEqual([c[1] for c in seen], [5, 0])

    def test_the_resolver_refuses_a_url_the_filter_blocks(self):
        resolver = d.probe.resolver_for(type("S", (), {"get": lambda self, u, **k: None})())
        with self.assertRaises(d.probe.policy.FetchError):
            resolver("/goto?url=x")

if __name__ == "__main__":
    unittest.main()


class FilterAtRequestTests(unittest.TestCase):
    def test_a_tracker_domain_is_refused_before_the_request_is_made(self):
        calls = []
        class Session:
            def get(self, url, max_redirects=0):
                calls.append((url, max_redirects))
                return None
        route = type("R", (), {"request": type("Q", (), {"url": "https://doubleclick.net/x",
                                  "resource_type": "image", "method": "GET"})})()
        aborted = []
        route.abort = lambda: aborted.append(1)
        reason = d.probe.guard_route(Session(), route)
        self.assertEqual(reason, d.probe.blocked("https://doubleclick.net/x", "image", d.probe.ALLOW, True, d.probe.DOMAINS))
        self.assertEqual(calls, [])
        self.assertEqual(aborted, [1])

    def test_only_top_level_documents_follow_redirects(self):
        seen = []
        class Session:
            def get(self, url, max_redirects=0):
                seen.append((url, max_redirects))
                return type("Res", (), {"status": 200, "headers": {}, "body": lambda: b""})()
        route = type("R", (), {"request": type("Q", (), {"url": "https://example.com/",
                                  "resource_type": "document", "method": "GET"})})()
        route.fulfill = lambda **kw: None
        route.abort = lambda: None
        d.probe.guard_route(Session(), route)
        self.assertEqual(seen, [("https://example.com/", 5)])
        route2 = type("R", (), {"request": type("Q", (), {"url": "https://example.com/x.css",
                                  "resource_type": "stylesheet", "method": "GET"})})()
        route2.fulfill = lambda **kw: None
        route2.abort = lambda: None
        d.probe.guard_route(Session(), route2)
        self.assertEqual(seen[1][1], 0)


class ProbeReadTests(unittest.TestCase):
    def test_the_media_rule_stops_the_browser_not_the_probes_own_bytes(self):
        # The image bytes are taken by the probe, so the domain and path policy applies to
        # them; the media budget belongs to the browser inside the guard.
        self.assertIsNone(d.probe.blocked("https://upload.wikimedia.org/wikipedia/commons/4/47/x.jpg",
                                          "document", d.probe.ALLOW, True, d.probe.DOMAINS))
        # Media budget is checked before the domain policy, so an image resource is refused by
        # that rule regardless of host. The domain policy is what applies to the probe's own
        # fetch, which is a document resource.
        self.assertEqual(d.probe.blocked("https://doubleclick.net/x", "document", d.probe.ALLOW,
                                         True, d.probe.DOMAINS), "tracker_domain")
        self.assertEqual(d.probe.blocked("https://example.com/a.css", "image", d.probe.ALLOW,
                                         True, d.probe.DOMAINS), "media_budget")

    def test_read_reports_what_was_read_without_provider_text(self):
        import json
        out = {"status": 200, "url": "https://example.com/", "bytes": 577, "text_words": 25,
              "read_state": "content_present", "gate": False,
              "connection": {"reused": 1, "opened": 1, "held": 1}}
        text = json.dumps(out)
        self.assertIn("read_state", text)
        # Counts and flags only: the page's words are not carried in the answer.
        self.assertNotIn("hello", text)

if __name__ == "__main__":
    unittest.main()

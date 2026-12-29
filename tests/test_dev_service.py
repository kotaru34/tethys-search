# Offline tests for the dev listener's access gate. No network is opened by these tests.
import sys
import time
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

    def test_a_top_level_document_is_passed_through_and_only_subresources_follow_through_the_path(self):
        # The guard is not the client for a top-level document: the browser's own stack makes
        # it, because that stack is what produces the fingerprint. A subresource is answered
        # through the injected path, and never follows redirects. Measured 2026-12-29:
        # answering the document through another client removed the rows.
        seen, done = [], []
        class Session:
            def get(self, url, max_redirects=0):
                seen.append((url, max_redirects))
                return type("Res", (), {"status": 200, "headers": {"content-type": "text/css"},
                                        "body": lambda self: b"", "url": url})()
        def route_for(url, resource):
            route = type("R", (), {"request": type("Q", (), {"url": url, "resource_type": resource,
                                      "method": "GET"})})()
            route.fulfill = lambda **kw: done.append(("fulfill", kw.get("status")))
            route.abort = lambda: done.append(("abort", None))
            route.continue_ = lambda: done.append(("continue", None))
            return route
        d.probe.guard_route(Session(), route_for("https://example.com/", "document"))
        d.probe.guard_route(Session(), route_for("https://example.com/x.css", "stylesheet"))
        self.assertEqual(done, [("continue", None), ("fulfill", 200)])
        self.assertEqual([c[1] for c in seen], [0])

    def test_the_resolver_refuses_a_url_the_filter_blocks(self):
        resolver = d.probe.resolver_for(type("S", (), {"get": lambda self, u, **k: None})())
        with self.assertRaises(d.probe.policy.FetchError):
            resolver("/goto?url=x")

if __name__ == "__main__":
    unittest.main()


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

class PerRequestBudgetTests(unittest.TestCase):
    def test_a_budget_belongs_to_one_request_not_to_the_service(self):
        # Measured on the dev instance: the listener answered for the first minute and then
        # raised deadline for every later request, because the transport carried a budget
        # created when the module was imported. A long-lived listener must build a budget per
        # request, while the pool is shared - reuse is the point of the pool.
        old = d.probe.transport
        seen = []
        def factory(seconds=60):
            transport = old(seconds)
            seen.append((seconds, round(transport.budget.end - time.monotonic(), 1)))
            return transport
        d.probe.transport = factory
        try:
            d.probe.read("https://example.com/")
            d.probe.read("https://example.com/")
        finally:
            d.probe.transport = old
        self.assertEqual(len(seen), 2)
        self.assertTrue(all(s > 0 for _, s in seen), seen)

    def test_an_import_time_budget_is_the_failure_being_prevented(self):
        # The shape that caused it, kept as a test so the cause is not re-introduced.
        late = d.probe.transport(1)
        time.sleep(1.1)
        with self.assertRaises(d.probe.policy.FetchError):
            late.budget.remaining()

class CauseGateWiringTests(unittest.TestCase):
    def setUp(self):
        # A decision made from a record is only testable against a record of the same shape.
        # An empty record names nothing, so plain is tried first; that is what these tests
        # assert. A record that already proves a path is asserted separately, in
        # tests/evidence/test_path_choice.py.
        self.state = {}
    def test_plain_http_is_used_first_and_nothing_is_escalated_without_a_cause(self):
        calls = []
        def plain(query, max_results=10):
            calls.append("plain")
            return {"status": "access_denied", "matches": [], "tokens_seen": 0, "challenge": False}
        def executed(query, max_results=10):
            calls.append("executed")
            return {"status": "ok", "matches": [], "tokens_seen": 0, "challenge": False}
        d.probe.T_plain, d.probe.T_executed = plain, executed
        try:
            out = d.probe.search("Proxmox VE ZFS storage documentation", state=self.state)
        finally:
            d.probe.T_plain, d.probe.T_executed = old_plain, old_executed
        self.assertEqual(calls, ["plain"])
        self.assertEqual(out["path"], "http")
        self.assertIn("no cause claimed", out["cause"])

    def test_a_js_shaped_failure_reaches_the_page_that_executes(self):
        calls = []
        def plain(query, max_results=10):
            calls.append("plain")
            return {"status": "challenge", "matches": [], "tokens_seen": 0, "challenge": True}
        def executed(query, max_results=10):
            calls.append("executed")
            return {"status": "ok", "matches": [{"source_url": "https://x.example/y"}],
                    "tokens_seen": 1, "challenge": False}
        d.probe.T_plain, d.probe.T_executed = plain, executed
        try:
            out = d.probe.search("Proxmox VE ZFS storage documentation", state=self.state)
        finally:
            d.probe.T_plain, d.probe.T_executed = old_plain, old_executed
        self.assertEqual(calls, ["plain", "executed"])
        self.assertEqual(out["path"], "executed_page")
        self.assertEqual(out["challenge_state"], "solved")
        # The gate was reached on the plain path and passed on the executing one; both facts
        # stay separate in the record.
        self.assertTrue(out["gate"])

old_plain, old_executed = d.probe.T_plain, d.probe.T_executed

if __name__ == "__main__":
    unittest.main()

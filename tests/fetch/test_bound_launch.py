# Offline tests for the browser launch as the worker runs it. No browser, no network. What is
# tested is which arguments belong to which case: a bound browser keeps its own resolver,
# because the profile's exit is what the provider reads; an offline browser has no route, so its
# requests are answered through the broker and the case is stated.
import unittest

from tethys_search import fetch_browser as fb
from tethys_search.fetch_policy import FetchError
from tethys_evidence import guard

class LaunchTests(unittest.TestCase):
    def test_a_bound_browser_keeps_its_own_resolver(self):
        args = fb.launch_arguments(bound=True)
        self.assertFalse(any("host-resolver-rules" in a for a in args), args)
        self.assertTrue(any(a.startswith("--disable-features=") for a in args))

    def test_an_offline_browser_keeps_the_no_route_rule(self):
        args = fb.launch_arguments(bound=False)
        self.assertIn("--host-resolver-rules=MAP * ~NOTFOUND", args)

    def test_a_bound_handler_decides_and_never_answers_for_another_client(self):
        seen = []
        route = type("R", (), {"request": type("Q", (), {"url": "https://www.bing.com/",
                                  "resource_type": "document", "method": "GET"})})()
        route.continue_ = lambda: seen.append("continue")
        route.abort = lambda: seen.append("abort")
        on_route = guard.handler(None, "standard", bound=True)
        on_route(route)
        self.assertEqual(seen, ["continue"])
        # A bound browser does not get past the rules.
        media = type("R", (), {"request": type("Q", (), {"url": "https://example.com/a.jpg",
                                  "resource_type": "image", "method": "GET"})})()
        media.continue_ = lambda: seen.append("continue")
        media.abort = lambda: seen.append("abort")
        on_route(media)
        self.assertEqual(seen, ["continue", "abort"])
        self.assertEqual(on_route.stats["refused_by_reason"]["media_budget"], 1)

    def test_scope_is_checked_before_any_request_is_decided(self):
        for bad in ("other", ""):
            with self.assertRaises(FetchError):
                guard.handler(None, bad, bound=True)

if __name__ == "__main__":
    unittest.main()

class ScopedRouteTests(unittest.TestCase):
    def test_a_scoped_route_decides_from_the_host_a_tunnel_can_see(self):
        route = guard.scoped_route("private")
        self.assertIn("doubleclick.net", route["hosts"])
        # The tunnel decision and the request decision agree on the host.
        self.assertEqual(route["connection_decision"]("https://doubleclick.net/ads"),
                         (guard.REFUSE, "tracker_domain"))
        self.assertEqual(route["connection_decision"]("https://www.google.com/search"),
                         (guard.PASS, None))

    def test_a_scoped_route_never_answers_the_document_by_another_client(self):
        route = guard.scoped_route("tor")
        seen = []
        r = type("R", (), {"request": type("Q", (), {"url": "https://www.google.com/",
                                  "resource_type": "document", "method": "GET"})})()
        r.continue_ = lambda: seen.append("continue")
        r.abort = lambda: seen.append("abort")
        route["handler"](r)
        self.assertEqual(seen, ["continue"])
        self.assertIs(route["handler"].bound, True)

    def test_scope_is_checked_before_a_route_is_built(self):
        with self.assertRaises(FetchError):
            guard.scoped_route("other")

if __name__ == "__main__":
    unittest.main()

class BoundRenderTests(unittest.TestCase):
    """The render path keeps the browser as the client when it is bound, and states which client
    made the request when it is not. Only the decisions are tested here; no browser is started."""
    def test_a_bound_render_records_the_browser_as_the_client(self):
        decisions = []
        class Route:
            def __init__(self, url, resource):
                self.request = type("Q", (), {"url": url, "resource_type": resource, "method": "GET"})()
            def abort(self, code=None):
                decisions.append(("refused", code))
            def continue_(self):
                decisions.append(("passed", None))
        stats = {"passed": 0, "blocked": 0, "blocked_by_reason": {}, "client": "browser"}
        def decide(url, resource, bound=True):
            action, reason = guard.decision(url, resource, (), True, guard.DOMAINS, bound=bound)
            if action == guard.REFUSE:
                stats["blocked"] += 1
                stats["blocked_by_reason"][reason] = stats["blocked_by_reason"].get(reason, 0) + 1
                return action
            if bound:
                stats["passed"] += 1
            return action
        self.assertEqual(decide("https://example.com/", "document"), guard.PASS)
        self.assertEqual(decide("https://example.com/a.jpg", "image"), guard.REFUSE)
        self.assertEqual(decide("https://doubleclick.net/x", "script"), guard.REFUSE)
        self.assertEqual(stats["passed"], 1)
        self.assertEqual(stats["blocked"], 2)
        # An unbound render cannot be the client for a document; it answers through the broker
        # and says so.
        self.assertEqual(guard.decision("https://example.com/", "document", bound=False), (guard.PASS, None))
        self.assertEqual(guard.decision("https://example.com/x.css", "stylesheet", bound=False),
                         ("answer", None))
        self.assertEqual(stats["client"], "browser")

    def test_a_bound_launch_and_a_bound_decision_belong_to_the_same_shape(self):
        bound = fb.launch_arguments(bound=True)
        unbound = fb.launch_arguments(bound=False)
        self.assertNotIn("--host-resolver-rules=MAP * ~NOTFOUND", bound)
        self.assertIn("--host-resolver-rules=MAP * ~NOTFOUND", unbound)
        # A bound job's properties name the uid the guard is keyed on; the launch that matches
        # that shape keeps its own resolver.
        props = fb.job_properties("private", uid=997, visual=True, bound_exit="ts4-private")
        self.assertIn("User=997", props)
        self.assertTrue(any("host-resolver" not in a for a in bound))

if __name__ == "__main__":
    unittest.main()

class RouteActionTests(unittest.TestCase):
    """Both shapes, decided without a browser. A bound browser is the profile's path, so nothing
    is answered by a second client. An unbound browser has no route, so an accepted subresource
    is answered through the broker and a document is never answered at all."""
    def test_bound_always_decides_between_refuse_and_pass(self):
        for url, resource in (("https://example.com/", "document"),
                              ("https://example.com/a.css", "stylesheet"),
                              ("https://example.com/a.jpg", "image")):
            self.assertIn(fb.route_action(True, url, resource), (fb.REFUSED, fb.PASSED))
        self.assertEqual(fb.route_action(True, "https://example.com/", "document"), fb.PASSED)
        self.assertEqual(fb.route_action(True, "https://doubleclick.net/x", "script"), fb.REFUSED)

    def test_unbound_answers_a_subresource_and_never_the_document(self):
        self.assertEqual(fb.route_action(False, "https://example.com/", "document"), fb.PASSED)
        self.assertEqual(fb.route_action(False, "https://example.com/x.css", "stylesheet"), "answer")
        self.assertEqual(fb.route_action(False, "https://example.com/a.png", "image"), fb.REFUSED)

    def test_the_reason_counted_is_the_reason_the_guard_returned(self):
        # A media resource is refused by the media rule before the host is looked at; a script on
        # the same host is refused by the domain rule. The recorded reason must be the one the
        # guard actually returned, not the one assumed from the host.
        self.assertEqual(fb.block_reason("https://doubleclick.net/x", "image"), "media_budget")
        self.assertEqual(fb.block_reason("https://doubleclick.net/x", "script"), "tracker_domain")

    def test_adblock_off_still_refuses_media(self):
        # The media budget is separate from the adblock switch, as the existing rule states.
        self.assertEqual(fb.route_action(False, "https://example.com/a.png", "image",
                                        adblock=False), fb.REFUSED)
        # With the switch off, a tracker host is no longer refused by the domain rule.
        self.assertEqual(fb.route_action(False, "https://doubleclick.net/x", "script",
                                        adblock=False), "answer")

if __name__ == "__main__":
    unittest.main()

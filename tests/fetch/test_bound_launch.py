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

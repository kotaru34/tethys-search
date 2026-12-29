# Offline tests for the executing path's guard. No browser, no network. What is tested is the
# decision: a top-level document is never answered, only passed; a subresource may be answered;
# a refused request is refused before anything is sent. A tunnel decides from the host only.
import unittest

from tethys_search.fetch_policy import FetchError

from tethys_evidence import guard

ALLOW = guard.validate_allow([]) if hasattr(guard, "validate_allow") else []

def route(url, resource):
    class R:
        def __init__(self):
            self.request = type("Q", (), {"url": url, "resource_type": resource, "method": "GET"})()
            self.done = []
        def abort(self):
            self.done.append(("abort", None))
        def continue_(self):
            self.done.append(("continue", None))
        def fulfill(self, **kw):
            self.done.append(("fulfill", kw.get("status")))
    return R()

class Session:
    def __init__(self):
        self.calls = []
    def get(self, url, max_redirects=0):
        self.calls.append((url, max_redirects))
        return type("Res", (), {"status": 200, "headers": {"content-type": "text/css"},
                                "body": lambda self: b"", "url": url})()

class DecisionTests(unittest.TestCase):
    def test_a_top_level_document_is_passed_not_answered(self):
        action, reason = guard.decision("https://www.google.com/search?q=x", "document")
        self.assertEqual(action, guard.PASS)
        self.assertIsNone(reason)

    def test_a_subresource_may_be_answered_through_the_profiles_path(self):
        action, _ = guard.decision("https://www.google.com/x.css", "stylesheet")
        self.assertEqual(action, guard.ANSWER)

    def test_a_tracker_domain_is_refused_whatever_the_resource_is(self):
        for resource in ("document", "script"):
            action, reason = guard.decision("https://doubleclick.net/x", resource)
            self.assertEqual(action, guard.REFUSE, resource)
            self.assertEqual(reason, "tracker_domain")

    def test_media_and_domain_rules_keep_the_documented_order(self):
        # A media resource is refused by the media rule first, whatever its host. The domain
        # rule is what applies to a non-media resource on the same host.
        self.assertEqual(guard.decision("https://doubleclick.net/x", "image"), (guard.REFUSE, "media_budget"))
        self.assertEqual(guard.decision("https://doubleclick.net/x", "script"), (guard.REFUSE, "tracker_domain"))

    def test_media_is_refused_before_any_request_is_made(self):
        action, reason = guard.decision("https://example.com/a.jpg", "image")
        self.assertEqual(action, guard.REFUSE)
        self.assertEqual(reason, "media_budget")

    def test_a_resolver_request_is_answered_and_never_passed(self):
        # The resolver is the same path the page used; it is not a browser document request,
        # so the pass rule does not apply to it.
        action, _ = guard.decision("https://www.google.com/goto?x", "document", resolver_path=True)
        self.assertEqual(action, guard.ANSWER)

class HandlerTests(unittest.TestCase):
    def test_the_document_continues_through_the_browsers_own_stack(self):
        session = Session()
        on_route = guard.handler(session)
        r = route("https://www.google.com/search?q=x", "document")
        on_route(r)
        self.assertEqual(r.done, [("continue", None)])
        self.assertEqual(session.calls, [])
        self.assertEqual(on_route.stats["passed"], 1)

    def test_a_refused_request_is_aborted_before_the_session_is_used(self):
        session = Session()
        on_route = guard.handler(session)
        # An image is refused by the media rule before the host is looked at, so the reason
        # counted here is the media rule; a document on the same host is refused by the domain
        # rule. Both are refused before any request is made.
        r = route("https://doubleclick.net/x", "image")
        on_route(r)
        self.assertEqual(r.done, [("abort", None)])
        self.assertEqual(session.calls, [])
        self.assertEqual(on_route.stats["refused_by_reason"]["media_budget"], 1)
        d = route("https://doubleclick.net/page", "document")
        on_route(d)
        self.assertEqual(d.done, [("abort", None)])
        self.assertEqual(session.calls, [])
        self.assertEqual(on_route.stats["refused_by_reason"]["tracker_domain"], 1)

    def test_a_subresource_is_answered_through_the_injected_path(self):
        session = Session()
        on_route = guard.handler(session)
        r = route("https://example.com/x.css", "stylesheet")
        on_route(r)
        self.assertEqual(r.done[0][0], "fulfill")
        self.assertEqual(session.calls, [("https://example.com/x.css", 0)])
        # Only top-level documents follow redirects, as the broker rule states.
        d = route("https://example.com/", "document")
        on_route(d)
        self.assertEqual(d.done, [("continue", None)])

class ConnectionTests(unittest.TestCase):
    def test_a_tunnel_decides_from_the_host_only(self):
        self.assertEqual(guard.connection_decision("https://doubleclick.net/ads"), (guard.REFUSE, "tracker_domain"))
        self.assertEqual(guard.connection_decision("https://www.google.com/search"), (guard.PASS, None))
        # A path rule is not claimed for a connection.
        self.assertEqual(guard.connection_decision("https://example.com/gtag/js"), (guard.PASS, None))

    def test_an_empty_or_invalid_host_is_refused(self):
        self.assertEqual(guard.connection_decision("https:///x"), (guard.REFUSE, "invalid_url"))

    def test_scoped_hosts_are_the_allow_list_plus_the_policy_domains(self):
        hosts = guard.hosts_for(["example.com"])
        self.assertIn("example.com", hosts)
        self.assertIn("doubleclick.net", hosts)
        self.assertNotIn("www.google.com", hosts)

class ResolverTests(unittest.TestCase):
    def test_the_resolver_uses_the_same_session_it_was_given(self):
        session = Session()
        resolve = guard.resolver(session)
        self.assertEqual(resolve("/goto?x"), "https://www.google.com/goto?x")
        self.assertEqual(session.calls, [("https://www.google.com/goto?x", 0)])
        self.assertEqual(resolve("/ck/a?u=x"), "https://www.bing.com/ck/a?u=x")
        self.assertEqual(len(session.calls), 2)

    def test_a_token_the_policy_refuses_is_not_decoded_through_another_client(self):
        session = Session()
        resolve = guard.resolver(session)
        with self.assertRaises(Exception):
            resolve("https://doubleclick.net/ck/a")
        self.assertEqual(session.calls, [])

    def test_an_empty_or_wrong_shape_token_is_not_decoded_through_another_client(self):
        session = Session()
        resolve = guard.resolver(session)
        for bad in ("", None, "not a token", "x/ck/a"):
            with self.assertRaises(Exception):
                resolve(bad)
        # Nothing was asked, so no second client was used.
        self.assertEqual(session.calls, [])

if __name__ == "__main__":
    unittest.main()

class BoundPathTests(unittest.TestCase):
    """A browser bound to a profile's exit makes its own requests through that exit. Nothing is
    answered by a second client, so the guard decides and lets the request go out through the
    browser's own stack. Measured 2026-12-29: this is the setting that returns rows."""
    def test_a_bound_browser_its_own_request_is_not_answered_by_another_client(self):
        action, reason = guard.decision("https://www.bing.com/", "document", bound=True)
        self.assertEqual(action, guard.PASS)
        self.assertIsNone(reason)
        # The rules still apply; a bound browser does not get past them.
        self.assertEqual(guard.decision("https://doubleclick.net/x", "image", bound=True),
                         (guard.REFUSE, "media_budget"))

    def test_an_unbound_namespace_browser_still_cannot_be_the_client_for_a_document(self):
        # The offline worker has no route, so a document it produces is answered by the broker.
        # That is stated by the path, not renamed as the executing path.
        self.assertEqual(guard.decision("https://www.google.com/search", "document"), (guard.PASS, None))
        self.assertEqual(guard.decision("https://example.com/x.css", "stylesheet"),
                         (guard.ANSWER, None))

    def test_a_resolver_request_goes_through_the_same_path_whatever_the_binding(self):
        self.assertEqual(guard.decision("https://www.google.com/goto?x", "document",
                                        bound=True, resolver_path=True), (guard.ANSWER, None))
        self.assertEqual(guard.decision("https://doubleclick.net/ck/a", "document",
                                        bound=True, resolver_path=True), (guard.REFUSE, "tracker_domain"))

    def test_a_bound_handler_continues_and_refuses_without_a_second_client(self):
        seen = []
        route = type("R", (), {"request": type("Q", (), {"url": "https://www.bing.com/",
                                  "resource_type": "document", "method": "GET"})})()
        route.continue_ = lambda: seen.append("continue")
        route.abort = lambda: seen.append("abort")
        on_route = guard.handler(None, "standard", bound=True)
        on_route(route)
        self.assertEqual(seen, ["continue"])
        self.assertEqual(on_route.bound, True)

    def test_answering_without_a_path_is_refused_rather_than_assumed(self):
        on_route = guard.handler(None, "standard")
        route = type("R", (), {"request": type("Q", (), {"url": "https://example.com/x.css",
                                  "resource_type": "stylesheet", "method": "GET"})})()
        route.abort = lambda: None
        route.continue_ = lambda: None
        with self.assertRaises(FetchError):
            on_route(route)

if __name__ == "__main__":
    unittest.main()

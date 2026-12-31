# Offline tests for the worker's visual operation. No browser, no network. What is tested is
# the contract the UI uses and the shape the path reports, not a provider answer.
import base64, hashlib, unittest

from tethys_search.fetch_policy import FetchError
from tethys_evidence import visual_worker as vw, visual_path as vp

JPEG = b"\xff\xd8fixtureimage\xff\xd9"
ROW = {'operation': 'visual_upload', 'provider': 'google_lens', 'profile': 'standard',
       'consent': True, 'image_b64': base64.b64encode(JPEG).decode(),
       'sha256': hashlib.sha256(JPEG).hexdigest(), 'mode': 'visual_similarity'}
IMAGE = "https://example.org/photo.jpg"

class FakeSession:
    def __init__(self, html):
        self.html, self.routes = html, []
    def route(self, pattern, handler):
        self.routes.append(handler)
    def get(self, url):
        self.last = url
        # A token is decoded by the provider, so the fake answers as a provider would: the
        # document comes back as itself, a /goto token comes back as an external page.
        answer = "https://shop.example.com/bottle" if "/goto" in url else url
        return type("R", (), {"url": answer})()
    def content(self):
        return self.html
    def wait_for_selector(self, selector, timeout=None):
        self.waited = selector

class NoGateFrame:
    """A page with no gate cannot be answered, so nothing is claimed as an answer for it."""
    def locator(self, selector):
        return type("N", (), {"count": lambda self: 0})()


class FakePage:
    def __init__(self, html):
        self.html, self.routes, self.visited, self.closed = html, [], [], False
        self.frames = [NoGateFrame()]
    def route(self, pattern, handler):
        self.routes.append(handler)
    def goto(self, url, timeout=None):
        self.visited.append(url)
    def wait_for_selector(self, selector, timeout=None):
        self.waited = selector
    def content(self):
        return self.html
    def close(self):
        self.closed = True

class FakeContext:
    def __init__(self, session, page=None):
        self.request, self.page, self.closed = session, page, False
    def new_page(self):
        return self.page or FakePage("")
    def close(self):
        self.closed = True

class FakeBrowser:
    own_route = True
    def __init__(self, html):
        self.request = FakeSession(html)
        self.page = FakePage(html)
        self.contexts = []
    def new_context(self, **kwargs):
        context = FakeContext(self.request, self.page)
        self.contexts.append(context)
        return context

LENS_HTML = ('<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=x">'
             '<span class="Yt787">Bottle</span></a></div>')
BING_HTML = '<li class="b_algo"><a href="https://shop.example.com/bottle"><h3>Bottle</h3></a></li>'

class ContractTests(unittest.TestCase):
    def test_the_request_shape_and_the_digest_are_checked_before_any_path_is_used(self):
        with self.assertRaises(FetchError):
            vw.decode(dict(ROW, sha256="wrong"))
        with self.assertRaises(FetchError):
            vw.decode(dict(ROW, image_b64="not base64!"))
        # The mode check belongs to the operation, and it happens before any path is used.
        browser = FakeBrowser(LENS_HTML)
        with self.assertRaises(FetchError):
            vw.visual_rows(dict(ROW, mode="related_search"), browser, IMAGE)
        # The scope check happened before a context was opened.
        self.assertEqual(browser.contexts, [])
        self.assertEqual(browser.request.routes, [])
        with self.assertRaises(FetchError):
            vw.visual_rows(dict(ROW, provider="other"), FakeBrowser(LENS_HTML), IMAGE)
        self.assertEqual(len(vw.decode(ROW)), len(JPEG))

    def test_rows_come_through_the_bound_path_and_the_document_maker_is_recorded(self):
        out = vw.visual_rows(ROW, FakeBrowser(LENS_HTML), IMAGE)
        self.assertEqual(out["path"], "executed_page")
        self.assertEqual(out["document_by"], "browser")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(len(out["matches"]), 1)
        self.assertEqual(out["matches"][0]["source_url"], "https://shop.example.com/bottle")

    def test_a_local_file_with_no_public_address_is_not_sent_as_a_provider_address(self):
        out = vw.visual_rows(ROW, FakeBrowser(LENS_HTML))
        self.assertEqual(out["error"], "public_image_url_required")
        self.assertEqual(out["matches"], [])

    def test_a_provider_whose_plain_path_produced_results_keeps_that_path(self):
        calls = []
        class Transport:
            profile = "standard"
        def visual_upload(row, transport):
            calls.append(row["provider"])
            return {"status": "ok", "matches": [], "provider": row["provider"]}
        original = vw.visual_upload
        vw.visual_upload = lambda row, t: calls.append(row["provider"]) or {"status": "ok", "matches": []}
        try:
            row = dict(ROW, provider="iqdb")
            out = vw.visual_rows(row, None, transport=object())
            self.assertEqual(calls, ["iqdb"])
        finally:
            vw.visual_upload = original
        with self.assertRaises(FetchError):
            vw.visual_rows(dict(ROW, provider="iqdb"), None)

    def test_a_bound_browser_is_refused_without_its_own_exit(self):
        for bad in (None, {}):
            with self.assertRaises(FetchError):
                vw.bound(FakeBrowser(LENS_HTML), "standard", bad)
        transit = {"profile": "standard", "host": "198.19.240.2"}
        self.assertEqual(vw.bound(FakeBrowser(LENS_HTML), "standard", transit)["profile"], "standard")
        with self.assertRaises(FetchError):
            vw.bound(FakeBrowser(LENS_HTML), "standard", {"profile": "private", "host": "x"})

    def test_a_browser_without_a_route_is_not_claimed_as_the_executing_path(self):
        browser = FakeBrowser(LENS_HTML)
        browser.own_route = False
        out = vw.visual_rows(ROW, browser, IMAGE)
        self.assertEqual(out["document_by"], "broker")
        self.assertEqual(out["path"], "broker_answered")
        # A bound path is the one that produced rows; an unbound one states which client made
        # the document. The two are never merged.
        bound = FakeBrowser(LENS_HTML)
        out2 = vw.visual_rows(ROW, bound, IMAGE)
        self.assertEqual(out2["path"], "executed_page")
        self.assertNotEqual(out2["path"], out["path"])

if __name__ == "__main__":
    unittest.main()

class ArgumentPositionTests(unittest.TestCase):
    """A positional argument that is not the one the function expects is not caught by a type
    check; it fails inside the function. The parameter is named so the call cannot be off by one."""
    def test_named_arguments_are_passed_to_the_right_parameters(self):
        out = vp.run(FakeBrowser(LENS_HTML), "google_lens", "https://lens.google.com/v3/upload?url=https%3A%2F%2Fexample.org%2Fa.jpg",
                     profile="standard", mode="visual_similarity", allow=(),
                     interfaces=["lo", "ens18"], max_results=20, own_route=True)
        self.assertEqual(out["path"], "executed_page")
        # An interface list is read as interfaces, not as a transit or a namespace.
        self.assertIsNone(out.get("transit"))

    def test_a_decision_and_the_names_it_was_decided_from_are_accepted_as_both(self):
        # A bool is not a list of names. The function accepts either form, so the same answer is
        # reached from a caller that already decided and from a caller that passes names.
        self.assertTrue(vp.has_route(True))
        self.assertFalse(vp.has_route(False))
        self.assertEqual(vp.route_decision(["lo"]), ["lo"])
        out = vp.rows_for_provider("google_lens", "https://example.org/a.jpg", interfaces=False)
        self.assertIsNone(out)
        out = vp.rows_for_provider("google_lens", "https://example.org/a.jpg", interfaces=["lo"])
        self.assertIsNone(out)

if __name__ == "__main__":
    unittest.main()

class CallShapeTests(unittest.TestCase):
    """A positional call that is off by one passes a value of the wrong kind and nothing in the
    code catches it. The test calls through the worker's own branch with a browser that records
    what it was asked to do, so the arguments are checked as they are used."""
    def test_the_branch_passes_the_arguments_to_the_named_parameters(self):
        import base64, hashlib
        from tethys_evidence import upload
        seen = {}
        def fake_rows(**kwargs):
            seen.update(kwargs)
            return {"status": "ok", "matches": []}
        transport = type("T", (), {"profile": "standard"})()
        jpeg = b"\xff\xd8fixtureimage\xff\xd9"
        row = {"operation": "visual_upload", "provider": "google_lens", "profile": "standard",
               "consent": True, "mode": "visual_similarity",
               "image_b64": base64.b64encode(jpeg).decode(),
               "sha256": hashlib.sha256(jpeg).hexdigest()}
        original = upload.visual_path.rows_for_provider
        try:
            upload.visual_path.rows_for_provider = fake_rows
            out = upload.worker_result(request=row, transport=transport)
        finally:
            upload.visual_path.rows_for_provider = original
        self.assertEqual(sorted(seen), sorted(["provider", "image", "profile", "mode",
                                               "allow", "max_results", "interfaces"]))
        # An interface decision is a value read from the process, not a positional argument.
        self.assertIsInstance(seen["interfaces"], bool)
        self.assertEqual(seen["profile"], "standard")
        self.assertEqual(out["status"], "ok")

if __name__ == "__main__":
    unittest.main()

class RouteDecisionTests(unittest.TestCase):
    """A decision and the names it was decided from are two different values. The function accepts
    either, so a caller that already decided is not forced to re-read the process, and a caller
    that passes names still gets the same answer."""
    def test_names_are_read_as_names(self):
        self.assertFalse(vp.has_route(["lo"]))
        self.assertFalse(vp.has_route([]))
        self.assertTrue(vp.has_route(["lo", "ens18"]))

    def test_a_decision_is_accepted_as_a_decision(self):
        self.assertTrue(vp.has_route(True))
        self.assertFalse(vp.has_route(False))

    def test_the_two_forms_agree_on_the_same_process(self):
        names = vp.route_decision(["lo"])
        self.assertEqual(names, ["lo"])
        self.assertEqual(vp.has_route(names), vp.has_route(False))

if __name__ == "__main__":
    unittest.main()

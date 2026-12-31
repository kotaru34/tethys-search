# Offline tests for the path that produces rows. No browser, no network. What is tested is the
# requirement, not a status: the path refuses a browser whose own route is not known, it keeps
# the document on the browser's stack when it has one, and it states which client made the
# document when it does not.
import unittest

from tethys_search.fetch_policy import FetchError
from tethys_evidence import executing as ex

PAGE = ('<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?url=CAESx">'
        '<span class="Yt787">Bottle model</span></span></a></div>')
BING = ('<li class="b_algo"><a href="https://shop.example.com/bottle">'
        '<h3>Bottle</h3></a></li>')
SERP = '<a href="/goto?url=x"><h3>Storage ZFS</h3></a><cite>pve.proxmox.com</cite>'

class FakePage:
    def __init__(self, html, url=""):
        self.html, self.url = html, url
        self.visited, self.waited = [], None
        self.closed = False
    def goto(self, url, timeout=None):
        self.visited.append(url)
        self.url = url
    def locator(self, selector):
        raise Exception("not used")
    def wait_for_selector(self, selector, timeout=None):
        self.waited = selector
    def route(self, pattern, handler):
        self.handler = handler
    def content(self):
        return self.html
    def close(self):
        self.closed = True

class FakeContext:
    def __init__(self, page, session):
        self.page, self.session, self.closed = page, session, False
    def new_page(self):
        return self.page
    def request(self):
        return self.session
    def close(self):
        self.closed = True

class FakeBrowser:
    own_route = True
    def __init__(self, page, session):
        self.page, self.session = page, session
    def new_context(self, **kwargs):
        return FakeContext(self.page, self.session)

def session():
    return type("S", (), {"get": lambda self, u, **k: type("R", (), {"url": u})()})()

class RequirementTests(unittest.TestCase):
    def test_a_browser_whose_own_route_is_unknown_is_not_this_path(self):
        page = FakePage(PAGE)
        browser = type("B", (), {"new_context": lambda self, **k: FakeContext(page, session())})()
        with self.assertRaises(FetchError) as caught:
            ex.google_image(browser, "standard", "https://example.org/photo.jpg")
        self.assertEqual(str(caught.exception), ex.BROWSER_REQUIRED)

    def test_a_document_the_browser_cannot_make_is_recorded_as_the_brokers(self):
        # The offline namespace has no route for the browser. The fact is stated; the result is
        # still read from what the page produced.
        page = FakePage(BING)
        browser = FakeBrowser(page, session())
        out = ex.bing_image(browser, "standard", "https://example.org/photo.jpg", own_route=False)
        self.assertEqual(out["document_by"], "broker")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["matches"][0]["source_url"], "https://shop.example.com/bottle")

    def test_a_document_the_browser_makes_through_its_own_stack_is_recorded_as_its_own(self):
        page = FakePage(SERP)
        # A token that comes back to the provider is not a source, so the resolver here has to
        # return an address outside the provider for a row to exist.
        def resolve(url):
            return "https://pve.proxmox.com/wiki/Storage:_ZFS"
        out = ex.run(FakeBrowser(page, type("S", (), {"get": lambda self, u, **k: type("R", (), {"url": resolve(u)})()})()), "standard", "google_serp",
                     "https://www.google.com/search?q=Proxmox", own_route=True)
        # The row shape itself is what is asserted: a page that executed and carried a token.
        self.assertEqual(out["document_by"], "browser")
        self.assertEqual(out["path"], "executed_page")
        self.assertEqual(out["settled"], True)
        self.assertEqual(out["matches"], [])

    def test_pages_and_contexts_are_closed_after_each_request(self):
        page = FakePage(BING)
        context = FakeContext(page, session())
        browser = type("B", (), {"own_route": True, "new_context": lambda self, **k: context})()
        ex.bing_image(browser, "standard", "https://example.org/photo.jpg")
        self.assertTrue(page.closed and context.closed)

    def test_scope_is_checked_before_any_page_is_opened(self):
        page = FakePage(BING)
        opened = []
        context = FakeContext(page, session())
        browser = type("B", (), {"own_route": True,
                                 "new_context": lambda self, **k: opened.append(1) or context})()
        with self.assertRaises(FetchError):
            ex.run(browser, "other", "google_lens", "https://lens.google.com/v3/upload",
                  own_route=True)
        self.assertEqual(opened, [])
        with self.assertRaises(FetchError):
            ex.run(FakeBrowser(page, session()), "standard", "unknown", "https://example.org/",
                   own_route=True)
        for bad in ("/tmp/local.jpg", "http://example.org/x.jpg", None, ""):
            with self.assertRaises(FetchError):
                ex.bing_image(FakeBrowser(page, session()), "standard", bad, own_route=True)
            with self.assertRaises(FetchError):
                ex.google_image(FakeBrowser(page, session()), "standard", bad, own_route=True)
        with self.assertRaises(FetchError):
            ex.run(FakeBrowser(page, session()), "other", "google_lens",
                   "https://lens.google.com/v3/upload", own_route=True)

    def test_an_out_of_range_mode_is_refused_before_the_page_is_read(self):
        page = FakePage(BING)
        with self.assertRaises(FetchError):
            ex.bing_image(FakeBrowser(page, session()), "standard",
                          "https://example.org/photo.jpg", mode="related_search", own_route=True)

    def test_the_row_shapes_are_the_ones_the_pages_were_observed_to_carry(self):
        for engine, value in (("google_serp", ex.SERP_ROW_SELECTOR),
                              ("bing_visual", ex.BING_ROW_SELECTOR),
                              ("google_lens", ex.LENS_ROW_SELECTOR)):
            self.assertEqual(ex.SELECTORS[engine], value)

if __name__ == "__main__":
    unittest.main()

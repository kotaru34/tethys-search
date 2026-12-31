# Offline tests for the executing path. No browser, no network: a fake page and a fake writer
# stand in for them. Fixtures use the class shapes the parsers actually observe.
import unittest

from tethys_search.fetch_policy import FetchError
from tethys_evidence import bing_visual as bv
from tethys_evidence.visual_exec import (BING_FILE_FIELD, BING_ROW_SELECTOR, LENS_FILE_FIELD,
                                         LENS_ROW_SELECTOR, bing_form_page, bing_multipart, bing_url_page,
                                         lens_tab_page, same_session_resolver)

BING_PAGE = ('<div class="iusc"><li class="b_algo"><a href="/ck/a?url=abc&token=x">'
             '<h3>Fixture title here</h3></h3></a></li></div>')
NO_ROW = '<html><body>no row block</body></html>'
LENS_PAGE_HTML = ('<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?xyz">'
                  '<span class="Yt787">Bottle model</span></a></div>')
TOKEN_PAGE = '<html>bcid=abcdefgh1234</html>'
TOKEN_AND_KEY = '<html>bcid=abcdefgh1234 skey=sessionkey1234</html>'
DATA = b"\xff\xd8fixture\xff\xd9"
JSON = ('{"_type":"Answers","tags":[{"actions":[{"actionType":"VisualSearch",'
        '"data":{"value":[{"hostPageUrl":"https://shop.example.com/bottle",'
        '"title":"Bottle"}]}}]}]}')


class Field:
    def __init__(self, present):
        self.present, self.touched = present, []
    def count(self):
        return 1 if self.present else 0
    @property
    def first(self):
        return self
    def set_input_files(self, path):
        self.touched.append(path)


class Field:
    def __init__(self, touched):
        self.touched = touched
    def set_input_files(self, path):
        self.touched.append(path)

class Locator:
    def __init__(self, present, touched=None):
        self.present, self.touched = present, (touched if touched is not None else [])
    def count(self):
        return 1 if self.present else 0
    @property
    def first(self):
        return Field(self.touched)


class FakePage:
    # `state` is what the provider issues after the form is submitted: the page reports it as
    # its own URL. The code must read it from the page, not build it.
    def __init__(self, url, html, row_present=True, form_present=True, state=None):
        self.url, self.html = url, html
        self.row_present, self.form_present, self.state = row_present, form_present, state
        self.waited, self.visited, self.touched = None, [], []
    def goto(self, url, timeout=None):
        self.url = self.state or url
        self.visited.append(url)
    def locator(self, selector):
        if selector == "input[type=file]":
            return Locator(self.form_present, self.touched)
        return Locator(self.row_present, self.touched)
    def wait_for_selector(self, selector, timeout=None):
        self.waited = selector
        if not self.row_present:
            raise RuntimeError("not present")
    def content(self):
        return self.html
    def close(self):
        pass


class FakeBrowser:
    def __init__(self, page):
        self.page = page
    def new_page(self):
        return self.page


def write(data):
    return "/tmp/offline-fixture.bin"


class ExecutedPathTests(unittest.TestCase):
    def test_bing_rows_come_from_the_pages_own_form_and_resolve_in_the_same_session(self):
        seen = []
        resolver = same_session_resolver(lambda u: seen.append(u) or "https://shop.example.com/bottle")
        page = FakePage("https://www.bing.com/images/search", BING_PAGE)
        out = bing_form_page(FakeBrowser(page), DATA, resolver, write)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["path"], "browser_form")
        self.assertTrue(page.touched)
        self.assertEqual(len(out["matches"]), 1)
        self.assertEqual(out["matches"][0]["source_url"], "https://shop.example.com/bottle")
        self.assertTrue(seen)
        # The field the page itself uses, from the captured markup.
        self.assertEqual(BING_FILE_FIELD, "imageBin")

    def test_a_page_without_the_upload_form_is_reported_as_no_form_not_as_no_result(self):
        page = FakePage("https://www.bing.com/images/search", BING_PAGE, form_present=False)
        out = bing_form_page(FakeBrowser(page), DATA, lambda u: u, write)
        self.assertEqual(out["error"], "upload_form_not_present")
        self.assertEqual(out["matches"], [])

    def test_no_row_block_is_reported_before_any_count_is_claimed(self):
        page = FakePage("https://www.bing.com/images/search", NO_ROW, row_present=False)
        out = bing_form_page(FakeBrowser(page), DATA, lambda u: "https://x.example/y", write)
        self.assertEqual(out["status"], "insufficient")
        self.assertEqual(out["matches"], [])
        self.assertEqual(page.waited, BING_ROW_SELECTOR)

    def test_the_lens_state_and_the_tab_are_read_from_what_the_page_carried(self):
        state = "https://www.google.com/search?vsrid=TESTSTATE"
        page = FakePage("https://lens.google.com", LENS_PAGE_HTML, form_present=False, state=state)
        resolver = same_session_resolver(lambda u: "https://source.example.com/photo")
        out = lens_tab_page(FakeBrowser(page), DATA, resolver, write, image_url="https://example.org/photo.jpg",
                            mode="visual_similarity")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(len(out["matches"]), 1)
        # The tab follows the provider's scheme and the mode the caller asked for, and the
        # state used is the one the page reported.
        self.assertEqual(out["state"], state + "&udm=44")
        self.assertEqual(page.visited[2], out["state"])
        # A local file path is never sent to the provider as a URL; the public URL is used
        # as the provider's own query parameter.
        self.assertIn("url=https%3A%2F%2Fexample.org%2Fphoto.jpg", page.visited[1])
        self.assertEqual(page.waited, LENS_ROW_SELECTOR)

    def test_a_local_path_is_not_invented_as_a_provider_url(self):
        page = FakePage("https://lens.google.com", LENS_PAGE_HTML, form_present=False)
        out = lens_tab_page(FakeBrowser(page), DATA, lambda u: u, write)
        self.assertEqual(out["error"], "no_upload_form_and_no_public_url")
        self.assertEqual(page.visited, ["https://lens.google.com"])

    def test_no_state_issued_is_not_reported_as_a_result(self):
        # The page reports its own URL; if it carries no provider state, nothing is built.
        page = FakePage("https://lens.google.com", LENS_PAGE_HTML, form_present=False,
                        state="https://lens.google.com/v3/upload")
        out = lens_tab_page(FakeBrowser(page), DATA, lambda u: u, write,
                            image_url="https://example.org/photo.jpg")
        self.assertEqual(out["error"], "no_state_issued")
        self.assertEqual(out["matches"], [])

    def test_an_unresolved_token_stays_a_hint_not_a_guess(self):
        resolver = same_session_resolver(lambda u: (_ for _ in ()).throw(FetchError("provider_redirect_blocked")))
        page = FakePage("https://lens.google.com", LENS_PAGE_HTML, form_present=False,
                        state="https://www.google.com/search?vsrid=TESTSTATE")
        out = lens_tab_page(FakeBrowser(page), DATA, resolver, write, image_url="https://example.org/photo.jpg")
        self.assertEqual(out["matches"], [])
        self.assertEqual(len(out["image_hints"]), 1)
        self.assertNotIn("source_url", out["image_hints"][0])

    def test_the_multipart_builds_the_fields_the_page_sends_as_text_parts(self):
        calls = []
        def post(url, body, mime):
            calls.append((url, body, mime))
            # Both values must come from what the first answer carried, or the second
            # request is never made.
            if len(calls) == 1:
                return 200, TOKEN_AND_KEY
            return 200, JSON
        out = bing_multipart(DATA, same_session_resolver(lambda u: u), post=post)
        body = calls[0][1]
        self.assertIn(b'name="imageBin"', body)
        self.assertIn(b'name="cbir"', body)
        # The captured page sends text parts, without a filename and without a per-part
        # content type. That is the shape being preserved here.
        self.assertNotIn(b'filename=', body)
        self.assertIn(b'Content-Disposition: form-data; name="cbir"', body)
        self.assertNotIn(b'name="p"', body)
        # The session key is what the URL carries; the token goes in the knowledge request
        # body, as the page sends it.
        self.assertIn("skey=sessionkey1234", calls[1][0])
        self.assertIn(b"imageInsightsToken", calls[1][1])
        self.assertIn(b"abcdefgh1234", calls[1][1])
        self.assertEqual(out["path"], "binary_part")
        self.assertEqual(len(out["matches"]), 1)

    def test_a_single_post_without_the_challenge_step_is_not_the_request(self):
        # Measured: one POST to kblob returns 400 because the challenge step the page performs
        # first is missing. The path must not pretend it is a complete request.
        with self.assertRaises(FetchError):
            bing_multipart(DATA, lambda u: u)

    def test_a_non_200_answer_is_not_treated_as_result(self):
        def post(url, body, mime):
            return 403, ""
        out = bing_multipart(DATA, lambda u: u, post=post)
        self.assertEqual(out["status"], "unavailable")
        self.assertEqual(out["http_status"], 403)

    def test_bytes_over_the_budget_are_refused_before_any_page_is_opened(self):
        opened = []
        browser = FakeBrowser(FakePage("", ""))
        browser.new_page = lambda: opened.append(1) or FakePage("", "")
        with self.assertRaises(FetchError):
            bing_form_page(browser, b"x" * (4 * 1024 * 1024 + 1), lambda u: u, write)
        self.assertEqual(opened, [])

    def test_bing_rows_are_read_from_the_pages_url_form_when_a_public_address_is_given(self):
        # Measured: this build's upload form answers 500 with no token, so the path that
        # produces rows is the provider's search-by-image page with the image as a URL.
        page = FakePage("https://www.bing.com/images/search", BING_PAGE)
        seen = []
        resolver = same_session_resolver(lambda u: seen.append(u) or "https://shop.example.com/bottle")
        out = bing_url_page(FakeBrowser(page), "https://example.org/photo.jpg", resolver)
        self.assertEqual(out["path"], "url_form")
        self.assertEqual(len(out["matches"]), 1)
        # The address used is the one the caller supplied; nothing was constructed.
        self.assertIn("url=https%3A%2F%2Fexample.org%2Fphoto.jpg", page.visited[0])
        self.assertTrue(page.waited)

    def test_bytes_with_no_public_address_are_not_sent_as_a_url(self):
        # A local file is not a provider URL. The path refuses it rather than inventing one.
        with self.assertRaises(FetchError):
            bing_url_page(FakeBrowser(FakePage("", "")), "/tmp/lens-fixture.jpg", lambda u: u)

    def test_pages_are_closed_after_each_request(self):
        closed = []
        page = FakePage("https://www.bing.com/images/search", BING_PAGE)
        page.close = lambda: closed.append(1)
        bing_form_page(FakeBrowser(page), DATA, lambda u: "https://x.example/y", write)
        self.assertEqual(closed, [1])

if __name__ == "__main__":
    unittest.main()

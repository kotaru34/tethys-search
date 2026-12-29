# Offline tests for the executing path. No browser, no network: a fake page and a fake session
# stand in for them. Fixtures use the class shapes the parsers actually observe.
import unittest

from tethys_search.fetch_policy import FetchError
from tethys_evidence import bing_visual as bv
from tethys_evidence.visual_exec import (BING_ROW_SELECTOR, LENS_ROW_SELECTOR, bing_rows,
                                         execute_image, lens_rows)

BING_PAGE = ('<div class="iusc"><li class="b_algo"><a href="/ck/a?url=abc&token=x">'
             '<h3>Fixture title here</h3></a></li></div>')
LENS_PAGE = ('<div class="vEWxFf RCxtQc my5z3d"><a class="LBcIee" href="/goto?xyz">'
             '<span class="Yt787">Bottle model</span></a></div>')
TOKEN_PAGE = '<html>bcid=abcdefgh1234</html>'
NO_TOKEN_PAGE = '<html>nothing issued</html>'
IMAGE_URL = "https://example.org/photo.jpg"
IMAGE_BYTES = b"\xff\xd8fixture\xff\xd9"


class FakePage:
    def __init__(self, url, html, present=True):
        self.url, self.html, self.present = url, html, present
        self.waited_for = None
    def goto(self, url, timeout=None):
        self.url = url
    def wait_for_selector(self, selector, timeout=None):
        self.waited_for = selector
        if not self.present:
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


class FakeResponse:
    def __init__(self, status, url, text="", content=None):
        self.status_code, self.url, self.text, self.content = status, url, text, content


class FakeSession:
    # One session for the image bytes, the upload and the token. Using a different exit for
    # any of them is the thing these tests guard against.
    def __init__(self, post_response, resolved=None, error=None, image_bytes=None):
        self.post_response, self.resolved, self.error = post_response, resolved, error
        self.image_bytes = image_bytes if image_bytes is not None else IMAGE_BYTES
        self.posted, self.gets = [], []
    def post(self, url, data=None, headers=None, timeout=None):
        self.posted.append((url, data, headers))
        return self.post_response
    def get(self, url, timeout=None):
        self.gets.append(url)
        if url == IMAGE_URL:
            return FakeResponse(200, url, content=self.image_bytes)
        if self.error is not None:
            raise self.error
        return FakeResponse(200, self.resolved)


class ExecutedPathTests(unittest.TestCase):
    def test_rows_are_resolved_through_the_injected_resolver_never_a_guess(self):
        seen = []
        def resolver(url):
            seen.append(url)
            return "https://shop.example.com/bottle"
        page = FakePage("https://www.bing.com/images/search", BING_PAGE)
        result = bing_rows(FakeBrowser(page), IMAGE_URL, resolver=resolver)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["matches"][0]["source_url"], "https://shop.example.com/bottle")
        self.assertEqual(result["path"], "executed_page")
        self.assertTrue(seen)

    def test_no_rows_is_reported_as_insufficient_before_any_count_is_claimed(self):
        page = FakePage("https://www.bing.com/images/search", BING_PAGE, present=False)
        result = bing_rows(FakeBrowser(page), IMAGE_URL)
        self.assertEqual(result["status"], "insufficient")
        self.assertEqual(result["rows_seen"], 0)
        self.assertEqual(page.waited_for, BING_ROW_SELECTOR)

    def test_lens_state_is_read_from_the_page_not_constructed(self):
        page = FakePage("https://lens.google.com/v3/upload", LENS_PAGE)
        result = lens_rows(FakeBrowser(page), IMAGE_URL, resolver=lambda u: "https://source.example.com/photo")
        self.assertEqual(result["state"], page.url)
        self.assertEqual(page.waited_for, LENS_ROW_SELECTOR)

    def test_an_unresolved_token_stays_a_hint_not_a_guess(self):
        def resolver(url):
            raise FetchError("provider_redirect_blocked")
        result = lens_rows(FakeBrowser(FakePage("https://lens.google.com/v3/upload", LENS_PAGE)),
                           IMAGE_URL, resolver=resolver)
        self.assertEqual(result["matches"], [])
        self.assertEqual(len(result["image_hints"]), 1)
        self.assertNotIn("source_url", result["image_hints"][0])

    def test_a_non_https_image_is_refused_before_any_page_is_opened(self):
        opened = []
        browser = FakeBrowser(FakePage("", ""))
        browser.new_page = lambda: opened.append(1) or FakePage("", "")
        for bad in ("http://example.org/a.jpg", "not a url", None):
            with self.assertRaises(FetchError):
                bing_rows(browser, bad)
            with self.assertRaises(FetchError):
                lens_rows(browser, bad)
        self.assertEqual(opened, [])

    def test_pages_are_closed_after_each_request(self):
        page = FakePage("https://www.bing.com/images/search", BING_PAGE)
        closed = []
        page.close = lambda: closed.append(1)
        bing_rows(FakeBrowser(page), IMAGE_URL, resolver=lambda u: "https://x.example/y")
        self.assertEqual(closed, [1])


class UploadShapeTests(unittest.TestCase):
    def test_upload_is_a_binary_part_not_an_encoded_string_field(self):
        # Measured: the base64 string field returns 400 while the binary part is what the
        # page itself sends.
        session = FakeSession(FakeResponse(200, "https://www.bing.com/images/search", TOKEN_PAGE),
                              "https://shop.example.com/bottle")
        execute_image(FakeBrowser(FakePage("https://www.bing.com/images/search", BING_PAGE)),
                     session, IMAGE_URL, "bing_visual")
        body = session.posted[0][1]
        self.assertIn(b"imageBin", body)
        self.assertIn(b"Content-Type: image/jpeg", body)
        self.assertNotIn(b"imageBase64", body)
        self.assertIn(IMAGE_URL, session.gets)

    def test_a_provider_outside_the_executing_paths_is_refused_before_any_request(self):
        calls = []
        session = FakeSession(None)
        session.post = lambda *a, **k: calls.append(a) or FakeResponse(200, "", "")
        for bad in ("iqdb", "tineye_searxng", "trace.moe", "unknown"):
            with self.assertRaises(FetchError):
                execute_image(FakeBrowser(FakePage("", "")), session, IMAGE_URL, bad)
        self.assertEqual(calls, [])

    def test_a_non_200_upload_answer_is_not_treated_as_result(self):
        session = FakeSession(FakeResponse(403, "https://www.bing.com/images/search", ""))
        out = execute_image(FakeBrowser(FakePage("https://www.bing.com/images/search", BING_PAGE)),
                            session, IMAGE_URL, "bing_visual")
        self.assertEqual(out["status"], "unavailable")
        self.assertEqual(out["http_status"], 403)
        self.assertEqual(out["matches"], [])

    def test_no_state_issued_by_the_page_is_reported_as_no_state_not_a_parse_failure(self):
        session = FakeSession(FakeResponse(200, "https://www.bing.com/images/search", NO_TOKEN_PAGE))
        out = execute_image(FakeBrowser(FakePage("https://www.bing.com/images/search", BING_PAGE)),
                            session, IMAGE_URL, "bing_visual")
        self.assertEqual(out["status"], "unavailable")
        self.assertFalse(out["token_present"])
        self.assertEqual(out["matches"], [])

    def test_the_token_is_read_from_what_the_page_returned(self):
        session = FakeSession(FakeResponse(200, "https://www.bing.com/images/search", TOKEN_PAGE),
                              "https://shop.example.com/bottle")
        out = execute_image(FakeBrowser(FakePage("https://www.bing.com/images/search", BING_PAGE)),
                            session, IMAGE_URL, "bing_visual")
        # tokens_from_page returns the value the page carried, so the state URL is
        # built from what was read, not from a constructed token.
        self.assertIn("abcdefgh1234", out["state"])
        self.assertEqual(out["status"], "ok")

    def test_an_unresolvable_token_stays_unresolved_and_is_not_replaced_by_a_guess(self):
        session = FakeSession(FakeResponse(200, "https://lens.google.com/v3/upload", ""),
                              error=FetchError("provider_redirect_blocked"))
        out = execute_image(FakeBrowser(FakePage("https://lens.google.com/v3/upload", LENS_PAGE)),
                           session, IMAGE_URL, "google_lens")
        self.assertEqual(out["matches"], [])
        self.assertEqual(len(out["image_hints"]), 1)

    def test_pages_are_closed_after_each_execution(self):
        page = FakePage("https://www.bing.com/images/search", BING_PAGE)
        closed = []
        page.close = lambda: closed.append(1)
        session = FakeSession(FakeResponse(200, "https://www.bing.com/images/search", TOKEN_PAGE),
                              "https://shop.example.com/bottle")
        execute_image(FakeBrowser(page), session, IMAGE_URL, "bing_visual")
        self.assertEqual(closed, [1])

class UploadEndpointTests(unittest.TestCase):
    def test_the_upload_posts_to_the_endpoint_the_page_itself_uses(self):
        # Captured from a real request, not from the result page URL.
        session = FakeSession(FakeResponse(200, "https://www.bing.com/images/kblob", TOKEN_PAGE),
                              "https://shop.example.com/bottle")
        execute_image(FakeBrowser(FakePage("https://www.bing.com/images/kblob", BING_PAGE)),
                     session, IMAGE_URL, "bing_visual")
        self.assertEqual(session.posted[0][0], "https://www.bing.com/images/kblob?iss=sbiupload&FORM=SBIIRP")
        self.assertEqual(bv.UPLOAD_PATH, "/images/kblob")

    def test_field_name_matches_the_real_page_markup(self):
        # The page names its upload field imageBin; that is what the multipart must carry.
        session = FakeSession(FakeResponse(200, "https://www.bing.com/images/kblob", TOKEN_PAGE),
                              "https://shop.example.com/bottle")
        execute_image(FakeBrowser(FakePage("", BING_PAGE)), session, IMAGE_URL, "bing_visual")
        body = session.posted[0][1]
        self.assertIn(b'name=\"imageBin\"', body)
        self.assertIn(b'name=\"cbir\"', body)

    def test_image_type_is_not_validated_here_and_is_not_claimed_as_validated(self):
        # Search said the field is not bound to JPEG. This module sends bytes as they are;
        # the refusal of a non-JPEG belongs to the pipeline, not to this path. So nothing
        # here may claim that a PNG is rejected.
        png = b"\x89PNG\r\n\x1a\nnot a jpeg"
        session = FakeSession(FakeResponse(200, "https://www.bing.com/images/kblob", TOKEN_PAGE),
                              "https://shop.example.com/bottle", image_bytes=png)
        execute_image(FakeBrowser(FakePage("", BING_PAGE)), session, IMAGE_URL, "bing_visual")
        # Bytes are passed through unchanged; nothing here inspects the image type.
        self.assertIn(png, session.posted[0][1])

    def test_the_knowledge_request_shape_is_what_the_page_sends(self):
        part = bv.knowledge_request("abcdefgh1234")
        self.assertEqual(part[0], "knowledgeRequest")
        self.assertIn(b"imageInsightsToken", part[1])
        url = bv.knowledge_url("sessionkey1234", "query")
        self.assertIn("skey=sessionkey1234", url)
        self.assertIn(bv.AJAX_FLAG, url)

if __name__ == "__main__":
    unittest.main()

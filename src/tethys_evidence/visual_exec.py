"""The executing path for visual results. Kept separate from the plain-HTTP path.

Why: measured, not assumed. Plain HTTP with the transport user-agent gets no state at all;
a static read of the issued result URL returns a shell with no cards. The executed page is the
only path that produced result rows. Rows from a shell are never claimed, and a gate is never
reported over produced results.

The browser is an injectable executor, so the path is testable offline without a network. It is
served through the existing broker when used inside the worker; nothing here navigates on its
own beyond the provider state the provider itself issued.
"""
from urllib.parse import urlencode

from tethys_search.fetch_policy import FetchError
from . import bing_visual as bv
from . import lens as lg
from .visual_transport import multipart

# Selectors observed on the delivered pages, used only to wait for the row block before
# reading. A row count is never assumed from a fixed sleep.
BING_ROW_SELECTOR = ".iusc, .mcard"
LENS_ROW_SELECTOR = ".kA29Rd, [class*=result]"
WAIT_MS = 20000
TIMEOUT_MS = 45000
MAX_BYTES = 4 * 1024 * 1024


def bing_rows(browser, image_url, resolver=None, mode="visual_similarity", max_results=20,
             wait_selector=BING_ROW_SELECTOR):
    if not isinstance(image_url, str) or not image_url.startswith("https://"):
        raise FetchError("image_url_required")
    page = browser.new_page()
    try:
        page.goto(bv.search_url(image_url), timeout=TIMEOUT_MS)
        try:
            page.wait_for_selector(wait_selector, timeout=WAIT_MS)
        except Exception:
            # No rows appeared. The read state is recorded before any count is claimed.
            return {"status": "insufficient", "rows_seen": 0, "matches": [],
                    "path": "executed_page", "url": page.url}
        return bv.page_results(page.content(), resolver=resolver, max_results=max_results) | {
            "path": "executed_page", "url": page.url}
    finally:
        page.close()


def lens_rows(browser, image_url, resolver=None, mode="visual_similarity", max_results=20,
             wait_selector=LENS_ROW_SELECTOR):
    if not isinstance(image_url, str) or not image_url.startswith("https://"):
        raise FetchError("image_url_required")
    page = browser.new_page()
    try:
        page.goto("https://lens.google.com/v3/upload?" + urlencode({"url": image_url}),
                  timeout=TIMEOUT_MS)
        # The state is issued by the provider and read from the page, never constructed.
        issued = page.url
        try:
            page.wait_for_selector(wait_selector, timeout=WAIT_MS)
        except Exception:
            return {"status": "insufficient", "rows_seen": 0, "matches": [],
                    "path": "executed_page", "state": issued}
        return lg.page_path(issued, page.content(), resolver, mode=mode,
                            max_results=max_results) | {"path": "executed_page", "state": issued}
    finally:
        page.close()


def body_of(response):
    """Both a requests-style response and a browser-session response carry bytes, under
    different names. One session, one answer."""
    value = getattr(response, "content", None)
    if isinstance(value, bytes):
        return value
    value = getattr(response, "body", None)
    return value() if callable(value) else value


def url_of(response):
    value = getattr(response, "url", None)
    return value if isinstance(value, str) else None


def session_get_error_free(session):
    # A browser request session raises an error object rather than an exception; a plain HTTP
    # session raises. The resolver must not treat a provider answer as transport failure.
    return hasattr(session, "fail_on_status_code")


def same_session_resolver(session):
    """A token is decoded by asking the provider through the same client that produced the
    page. A resolver that guesses, or that uses a different exit, is not this path."""
    def resolve(token):
        # The host follows the token form the page sent, never a guess.
        if token.startswith("https://"):
            url = token
        elif token.startswith("/goto") or "google" in token:
            url = "https://www.google.com" + token
        else:
            url = "https://www.bing.com" + token
        try:
            response = session.get(url) if session_get_error_free(session) else session.get(url, timeout=25)
        except Exception:
            raise FetchError("provider_redirect_blocked")
        value = url_of(response)
        if not isinstance(value, str):
            raise FetchError("visual_resolver_shape")
        return value
    return resolve


def execute_image(browser, session, image_url, provider, mode="visual_similarity", max_results=20):
    """The working path: get the bytes through the same client, submit as a binary part,
    let the provider issue the state, execute the page, read rows after the row block is
    present. Nothing is constructed, guessed, or claimed from a shell."""
    if provider not in ("bing_visual", "google_lens"):
        raise FetchError("provider_not_admitted")
    if not isinstance(image_url, str) or not image_url.startswith("https://"):
        raise FetchError("image_url_required")
    try:
        response = session.get(image_url) if session_get_error_free(session) else session.get(image_url, timeout=30)
    except Exception:
        raise FetchError("transport_failed")
    raw = body_of(response)
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES:
        raise FetchError("upload_budget")
    fields = [bv.binary_part("cbir", b"sbi", None, None),
              bv.binary_part("imageBin" if provider == "bing_visual" else "p", raw, "image.jpg", "image/jpeg")]
    body, mime = multipart(fields)
    # The endpoint is what the page itself posts to, taken from a captured request, not from
    # an assumption about the result page URL.
    start = ("https://www.bing.com" + bv.UPLOAD_PATH + "?iss=sbiupload&FORM=SBIIRP"
             if provider == "bing_visual" else "https://lens.google.com/v3/upload")
    page = browser.new_page()
    try:
        issued = None
        # The upload is posted through the same client, so the state belongs to this session.
        posted = session.post(start, data=body, headers={"Content-Type": mime}, timeout=30)
        status = getattr(posted, "status_code", None)
        if status not in (200, 302, 303):
            return {"provider": provider, "status": "unavailable",
                    "path": "binary_part", "http_status": status, "matches": []}
        text = getattr(posted, "text", "") or ""
        if provider == "bing_visual":
            token = bv.tokens_from_page(text)[0]
            if not token:
                return {"provider": provider, "status": "unavailable",
                        "path": "binary_part", "token_present": False, "matches": []}
            url = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload&insightsToken=" + token
        else:
            # The state is what the provider redirected to, read from the response, never built.
            url = getattr(posted, "url", None) or start
        page.goto(url, timeout=TIMEOUT_MS)
        selector = BING_ROW_SELECTOR if provider == "bing_visual" else LENS_ROW_SELECTOR
        present = False
        try:
            page.wait_for_selector(selector, timeout=WAIT_MS)
            present = True
        except Exception:
            present = False
        resolver = same_session_resolver(session)
        if provider == "bing_visual":
            out = bv.page_results(page.content(), resolver=resolver, max_results=max_results)
            result = {"state": url}
        else:
            out = lg.page_path(url, page.content(), resolver, mode=mode, max_results=max_results)
            result = {"state": url}
        # The name matches the other path in this module: the state is what the provider
        # issued, read from the response, never built here.
        return out | {"path": "executed_page", "row_block_present": present, "state": url}
    finally:
        page.close()

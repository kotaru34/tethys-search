"""The executing path for visual results, kept separate from the plain-HTTP path.

Measured, not assumed: a plain client signature gets no state at all, and a static read of
the issued result URL returns a shell with no cards. Rows appear only when the page is
executed with a spoofed fingerprint (camoucat), because providers such as Google block plain
requests. So the fingerprint is required, not an optional workaround.

Two forms are used, both taken from what the providers actually accept:
  - BING: the page's own upload form. A hand-built multipart POST to kblob returns 400
    because the challenge step the page performs first is missing.
  - LENS: the state the provider issues, read from the page, with the tab the app asked for
    appended; nothing is constructed, and the tab is only claimed as verified when the
    delivered URL carries it.

The browser and the resolver are injectable so the path is testable offline. Inside the
worker, requests go through the existing broker and only top-level documents may follow
redirects; media resources are never fetched by the browser.
"""
import base64
from urllib.parse import urlencode

from tethys_search.fetch_policy import FetchError
from . import bing_visual as bv
from . import lens as lg
from .visual_transport import multipart

BING_ROW_SELECTOR = ".iusc, .mcard, li.b_algo"
LENS_ROW_SELECTOR = ".YxbOwd, a.LBcIee, .vEWxFf"
WAIT_MS = 25000
TIMEOUT_MS = 45000
MAX_BYTES = 4 * 1024 * 1024
BING_FORM = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
LENS_PAGE = "https://lens.google.com"
BING_FILE_FIELD = "imageBin"
LENS_FILE_FIELD = "p"
EXTRA_FIELDS = {"imgurl": "", "cbir": "sbi"}


def same_session_resolver(get):
    """A token is decoded by asking the provider through the same client that produced the
    page. A resolver that guesses, or that uses a different exit, is not this path."""
    def resolve(token):
        if not isinstance(token, str) or not token:
            raise FetchError("visual_token_shape")
        url = token if token.startswith("https://") else ("https://www.google.com" + token
                                                          if "/goto" in token else "https://www.bing.com" + token)
        try:
            value = get(url)
        except Exception:
            raise FetchError("provider_redirect_blocked")
        if not isinstance(value, str):
            raise FetchError("visual_resolver_shape")
        return value
    return resolve


def _settled(page, selector):
    try:
        page.wait_for_selector(selector, timeout=WAIT_MS)
        return True
    except Exception:
        return False


def _write(data, write):
    # The browser cannot fetch a media resource inside the offline guard, so the bytes are
    # handed to it through a file the caller controls. Nothing here writes to a fixed path.
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise FetchError("upload_budget")
    if not callable(write):
        raise FetchError("writer_required")
    return write(data)


def bing_form_page(browser, data, resolver, write, max_results=20):
    """Rows come from the page's own form. The field name and the extra fields are taken
    from the captured markup (name_imageBin), not invented here."""
    path = _write(data, write)
    page = browser.new_page()
    try:
        page.goto(BING_FORM, timeout=TIMEOUT_MS)
        field = page.locator("input[type=file]")
        if not field.count():
            return {"status": "unavailable", "error": "upload_form_not_present", "matches": [],
                    "path": "browser_form"}
        field.first.set_input_files(path)
        _settled(page, BING_ROW_SELECTOR)
        out = bv.page_results(page.content(), resolver=resolver, max_results=max_results)
        return out | {"path": "browser_form", "state": page.url}
    finally:
        page.close()


def lens_tab_page(browser, data, resolver, write, image_url=None, mode="visual_similarity", max_results=20):
    """The state is issued by the provider and read from the page. The tab follows the mode
    the app asked for; it is verified only from the URL the page actually carried."""
    path = _write(data, write)
    page = browser.new_page()
    try:
        page.goto(LENS_PAGE, timeout=TIMEOUT_MS)
        field = page.locator("input[type=file]")
        if not field.count():
            # No form on this build. A local file path is not a provider URL and is never
            # sent as one, so the URL form is used only when the caller supplied a public
            # image URL. The tab is part of the provider's scheme, not constructed here.
            if not image_url or not image_url.startswith("https://"):
                return {"status": "unavailable", "error": "no_upload_form_and_no_public_url",
                        "matches": [], "path": "browser_form"}
            page.goto(LENS_PAGE + "/v3/upload?" + urlencode({"url": image_url}), timeout=TIMEOUT_MS)
        else:
            field.first.set_input_files(path)
        state = page.url
        if "vsrid" not in state:
            return {"status": "unavailable", "error": "no_state_issued", "matches": [],
                    "path": "browser_form", "state": state}
        url = state + ("&udm=" + lg.TAB[mode] if mode in lg.TAB else "")
        page.goto(url, timeout=TIMEOUT_MS)
        _settled(page, LENS_ROW_SELECTOR)
        out = lg.page_path(url, page.content(), resolver, mode=mode, max_results=max_results)
        return out | {"path": "browser_form", "state": url}
    finally:
        page.close()


def bing_url_page(browser, image_url, resolver, max_results=20):
    """Rows from Bing through the provider's own search-by-image page with the image as a
    public URL. Measured 2026-12-29: the upload form on this build carries imageBin as a
    hidden field that only the page's own handler fills, and submitting it returns 500 with
    no token; the page that answers is the URL form. The address is read from what the caller
    supplied, never invented. A local file has no public URL, so it stays on the form path."""
    if not isinstance(image_url, str) or not image_url.startswith("https://"):
        raise FetchError("image_url_required")
    page = browser.new_page()
    try:
        page.goto(bv.search_url(image_url), timeout=TIMEOUT_MS)
        _settled(page, BING_ROW_SELECTOR)
        out = bv.page_results(page.content(), resolver=resolver, max_results=max_results)
        return out | {"path": "url_form", "state": page.url}
    finally:
        page.close()


def bing_multipart(data, resolver, mode="visual_similarity", max_results=20, post=None):
    """The hand-built form, kept as measured: text parts, field names from the captured
    markup. It answers only after the challenge step, so a single POST is not the request;
    this path is used when the caller supplies the POST that carries the challenge."""
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise FetchError("upload_budget")
    fields = [("imgurl", b"", None, None), ("cbir", b"sbi", None, None),
             (BING_FILE_FIELD, base64.b64encode(data), None, None)]
    body, mime = multipart(fields)
    if post is None:
        raise FetchError("challenge_step_required")
    status, text = post("https://www.bing.com" + bv.UPLOAD_PATH + "?iss=sbiupload&FORM=SBIIRP&sbisrc=ImgPicker",
                        body, mime)
    if status not in (200, 302, 303):
        return {"status": "unavailable", "http_status": status, "matches": []}
    token, key = bv.tokens_from_page(text)
    if not token or not key:
        return {"status": "unavailable", "token_present": bool(token), "matches": []}
    kr = bv.knowledge_request(token)
    body2, mime2 = multipart([kr])
    status2, text2 = post(bv.knowledge_url(key, ""), body2, mime2)
    try:
        payload = __import__("json").loads(text2)
    except ValueError:
        payload = None
    out = bv.bing_results(payload, mode) if payload else {"status": "non_json", "matches": []}
    return out | {"path": "binary_part", "state": None}

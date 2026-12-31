"""The visual path that produces rows, as one path used by the worker and the listener.

Measured on the same image and the same exit: plain HTTP gets no state at all from Google, and
Bing's knowledge API answers with an empty section for an image the executed page produced rows
for. So this is the path that produces results, not an optional improvement.

Two conditions are required, checked here rather than assumed:
  - the browser makes the top-level document through its own stack. A document answered by
    another client is read as that client by the provider; that is what removed the rows;
  - the browser, the guard and the resolver name one profile. The exit is that profile's exit,
    and a token is decoded through the same session that produced the page.

When the browser has no route of its own - the offline namespace, where all web access goes
through the Unix broker - it cannot make a document itself. That case is not renamed: the path
states which client made the document. A row is still a row.

The browser is injectable so the path is testable offline.
"""
from urllib.parse import quote

from tethys_search.fetch_policy import FetchError
from tethys_search.fetch_filters import DOMAINS
from . import guard
from . import bing_visual as bv, google_serp as gs, lens as lg
from .visual_exec import BING_ROW_SELECTOR, LENS_ROW_SELECTOR, _settled
from .visual_normalize import MODES

# The shapes an executed page was observed to carry. Result links on a page that executes are
# opaque tokens, not plain hrefs, so a selector for hrefs finds nothing. Measured 2026-12-28.
SERP_ROW_SELECTOR = "a[href^='/goto'], a[href^='/url']"

TIMEOUT_MS = 45000
SELECTORS = {"google_serp": SERP_ROW_SELECTOR, "bing_visual": BING_ROW_SELECTOR,
             "google_lens": LENS_ROW_SELECTOR}
BROWSER_REQUIRED = "executing_browser_required"

def parse(engine, content, resolver, profile, mode="visual_similarity", max_results=20):
    if engine not in SELECTORS:
        raise FetchError("provider_not_admitted")
    if engine == "google_serp":
        return gs.serp_results(content, resolver=resolver, max_results=max_results)
    if engine == "bing_visual":
        if mode not in bv.VALID_MODES:
            raise FetchError("invalid_visual_mode")
        return bv.page_results(content, resolver=resolver, max_results=max_results)
    if mode not in MODES:
        raise FetchError("invalid_visual_mode")
    parsed = lg.parse_page(content.encode("utf-8", "replace") if isinstance(content, str) else content)
    return lg.normalize(parsed, mode, False, profile, resolver)

def open_path(browser, profile, allow=(), enabled=True, domains=None, own_route=None):
    """One profile: the browser, the guard and the resolver all name it."""
    if profile not in guard.PROFILES:
        raise FetchError("profile_scope")
    if own_route is None:
        flag = getattr(browser, "own_route", None)
        if flag is None:
            raise FetchError(BROWSER_REQUIRED)
        own_route = bool(flag)
    domains = domains or DOMAINS
    context = browser.new_context(service_workers="block", accept_downloads=False,
                                  java_script_enabled=True)
    session = context.request
    return {"profile": profile, "context": context, "session": session,
            "guard": guard.handler(session, profile, allow, enabled, domains),
            "resolver": guard.resolver(session, profile),
            # Not renamed: the offline browser cannot make a document itself, so the answer
            # comes from the broker. The fact is carried in the result.
            "document_by": "browser" if own_route else "broker"}

def run(browser, profile, engine, url, mode="visual_similarity", allow=(), max_results=20,
        own_route=None):
    if engine not in SELECTORS:
        raise FetchError("provider_not_admitted")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise FetchError("image_url_required")
    if mode not in MODES:
        raise FetchError("invalid_visual_mode")
    bundle = open_path(browser, profile, allow, own_route=own_route)
    page = bundle["context"].new_page()
    handler = bundle["guard"]
    try:
        page.route("**/*", handler)
        page.goto(url, timeout=TIMEOUT_MS)
        settled = _settled(page, SELECTORS[engine])
        try:
            out = parse(engine, page.content(), bundle["resolver"], profile, mode, max_results)
        except FetchError as exc:
            out = {"status": exc.code, "matches": []}
        return out | {"provider": engine, "path": "executed_page", "settled": settled,
                      "document_by": bundle["document_by"], "guard_stats": dict(handler.stats)}
    finally:
        page.close()
        bundle["context"].close()

def google_text(browser, profile, query, allow=(), max_results=20, own_route=None):
    return run(browser, profile, "google_serp",
               "https://www.google.com/search?q=" + quote(query, safe=""),
               allow=allow, max_results=max_results, own_route=own_route)

def public_image(image_url):
    # A local file path is not a provider address. It was being put into the query string as if
    # it were one, so the page was asked for an image that does not exist at that address.
    if not isinstance(image_url, str) or not image_url.startswith("https://"):
        raise FetchError("public_image_url_required")
    return image_url


def google_image(browser, profile, image_url, mode="visual_similarity", allow=(), max_results=20,
                own_route=None):
    image = public_image(image_url)
    return run(browser, profile, "google_lens", "https://lens.google.com/v3/upload?url=" +
               quote(image, safe=""), mode=mode, allow=allow, max_results=max_results,
               own_route=own_route)

def bing_image(browser, profile, image_url, mode="visual_similarity", allow=(), max_results=20,
              own_route=None):
    image = public_image(image_url)
    return run(browser, profile, "bing_visual",
               "https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=" +
               quote(image, safe=""), mode=mode, allow=allow, max_results=max_results,
               own_route=own_route)

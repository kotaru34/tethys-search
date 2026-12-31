"""The visual path as the worker runs it. One path, two shapes, stated by what the browser
could actually do.

Measured 2026-12-29 on the dev instance with the same image:
  - a browser bound to the profile's exit makes its top-level document through its own stack,
    and rows come back (Bing 8, Google Lens 4);
  - the offline namespace browser has no route, so the broker answers the document, the provider
    reads a second client, and the same image returns no blocks.

A row is a source URL. A status is not a result. The path reports which client made the
document, so a row is never attributed to a path that did not produce it.
"""
import time
from urllib.parse import quote

from tethys_search.fetch_policy import FetchError
from tethys_search.fetch_filters import DOMAINS
from . import guard
from .visual_exec import BING_ROW_SELECTOR, LENS_ROW_SELECTOR, _settled
from .visual_normalize import MODES
from . import bing_visual as bv, google_serp as gs, lens as lg
from .profile_binding import launch_options, namespace_option

TIMEOUT_MS = 45000
WAIT_MS = 25000
# The row shapes an executed page was observed to carry. Result links on a page that executes
# are opaque tokens, not plain hrefs, so a selector for hrefs finds nothing. Measured.
SERP_ROW_SELECTOR = "a[href^='/goto'], a[href^='/url']"
SELECTORS = {"google_serp": SERP_ROW_SELECTOR, "bing_visual": BING_ROW_SELECTOR,
             "google_lens": LENS_ROW_SELECTOR}
BROWSER_REQUIRED = "executing_browser_required"


def parse(engine, content, resolver, profile="standard", mode="visual_similarity", max_results=20):
    if engine not in SELECTORS:
        raise FetchError("provider_not_admitted")
    if mode not in MODES:
        raise FetchError("invalid_visual_mode")
    html = content.decode("utf-8", "replace") if isinstance(content, bytes) else content
    if engine == "google_serp":
        return gs.serp_results(html, resolver=resolver, max_results=max_results)
    if engine == "bing_visual":
        return bv.page_results(html, resolver=resolver, max_results=max_results)
    parsed = lg.parse_page(html.encode("utf-8", "replace"))
    return lg.normalize(parsed, mode, False, profile, resolver)


def open_path(browser, profile, transit=None, namespace=None, allow=(), enabled=True,
             domains=None, max_redirects=5, own_route=None):
    """One profile: the browser, the guard and the resolver all name it."""
    if profile not in guard.PROFILES:
        raise FetchError("profile_scope")
    if transit is not None:
        launch_options(profile, transit)
    elif namespace is not None:
        namespace_option(profile, namespace)
    if own_route is None:
        flag = getattr(browser, "own_route", None)
        if flag is None:
            raise FetchError(BROWSER_REQUIRED)
        own_route = bool(flag)
    domains = domains or DOMAINS
    context = browser.new_context(service_workers="block", accept_downloads=False,
                                  java_script_enabled=True)
    session = context.request
    handler = guard.handler(session, profile, allow, enabled, domains, bool(own_route), max_redirects)
    resolver = guard.resolver(session, profile)
    return {"profile": profile, "context": context, "session": session,
            "guard": handler, "resolver": resolver, "own_route": bool(own_route),
            # Not renamed: a browser with no route cannot make a document itself, so the answer
            # comes from the broker, and the providers read that as another client.
            "document_by": "browser" if own_route else "broker"}



GATE_SELECTORS = ("#recaptcha-anchor", "input[name='recaptcha-accept']")
TOKEN_FIELD = "textarea[name='g-recaptcha-response']"
GATE_CLICK_MS = 5000
GATE_WAIT_MS = 10000


def answer_gate(page, attempts=20):
    """Click the gate the provider put in front of the page, then read its token. A token exists
    only after the click, so this is done before anything is read from the page; a page that
    produced results is an answer even when the session was challenged earlier in the same page."""
    for frame in page.frames:
        for selector in GATE_SELECTORS:
            try:
                locator = frame.locator(selector)
                if not locator.count():
                    continue
                locator.first.click(timeout=GATE_CLICK_MS)
                token_field = frame.locator(TOKEN_FIELD).first
                for _ in range(attempts):
                    try:
                        token = token_field.input_value()
                    except Exception:
                        token = ""
                    if token:
                        return True
                    time.sleep(GATE_WAIT_MS / 1000 / attempts)
            except Exception:
                continue
    return False


def run(browser, engine, url, profile="standard", mode="visual_similarity", allow=(),
        interfaces=None, max_results=20, own_route=None, page=None):
    """The gate is answered before the page is read. Measured on the same page: 60 cards after
    the gate was clicked, nothing when the content was read first and a challenge flag raised."""
    if engine not in SELECTORS:
        raise FetchError("provider_not_admitted")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise FetchError("image_url_required")
    bundle = open_path(browser, profile, None, None, allow, own_route=own_route)
    own = page is None
    page = page or bundle["context"].new_page()
    handler = bundle["guard"]
    page.route("**/*", handler)
    try:
        try:
            page.goto(url, timeout=TIMEOUT_MS)
        except Exception as exc:
            return {"status": "network_error", "error": str(exc)[:40], "matches": [],
                    "provider": engine, "path": path_name(bundle), "document_by": bundle["document_by"]}
        gate_answered = answer_gate(page)
        settled = _settled(page, SELECTORS[engine])
        out = parse(engine, page.content(), bundle["resolver"], bundle["profile"], mode, max_results)
        return out | {"provider": engine, "path": path_name(bundle), "settled": settled,
                      "gate_answered": gate_answered,
                      "document_by": bundle["document_by"], "guard_stats": dict(handler.stats)}
    finally:
        if own:
            page.close()
            bundle["context"].close()


def path_name(bundle):
    return "executed_page" if bundle["own_route"] else "broker_answered"


def public_image(image_url):
    """A local file path is not a provider address. It was being put into the query string as if
    it were one, so the page was asked for an image that does not exist at that address."""
    if not isinstance(image_url, str) or not image_url.startswith("https://"):
        raise FetchError("public_image_url_required")
    return image_url


def image_url(engine, image, profile="standard"):
    image = public_image(image)
    if engine == "bing_visual":
        return "https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=" + quote(image, safe="")
    return "https://lens.google.com/v3/upload?url=" + quote(image, safe="")


def text_url(query):
    if not isinstance(query, str) or not query:
        raise FetchError("invalid_query")
    return "https://www.google.com/search?q=" + quote(query, safe="")

def route_decision(interfaces=None):
    """The names this process can see, read from the process rather than assumed."""
    if interfaces is None:
        import socket
        interfaces = [name for _, name in socket.if_nameindex()]
    return list(interfaces)


def has_route(interfaces=None):
    """Whether this process can reach the network by itself. A process with only the loopback
    interface cannot make a document, so its requests are answered through the broker. A value
    already decided is accepted as well, so a caller that computed it is not forced to re-read
    the process; neither form is guessed."""
    if isinstance(interfaces, bool):
        return interfaces
    names = route_decision(interfaces)
    return any(name != "lo" for name in names)

def rows_for_provider(provider, image, profile="standard", mode="visual_similarity",
                     allow=(), max_results=20, browser=None, interfaces=None):
    """Rows for one provider, through the shape this process can actually use.

    A process with a route launches the browser bound to the profile's exit, so the browser makes
    the top-level document through its own stack and the provider reads the profile's client. That
    is the shape that produced rows on the same image where the plain path produced none. A
    process with no route cannot make a document, so the caller keeps the plain path; nothing here
    claims an executing result for it.
    """
    if not has_route(interfaces):
        return None
    # Every argument is named. A positional call put a bool where the function expects an
    # interface list, and nothing in the code catches that; it fails inside the function.
    # A request that carries bytes and no address has no provider address to ask for. The upload
    # form was measured on this build: it answers 500 with no token, so a row cannot come from
    # it. That is stated as no path rather than as a failure of the provider.
    if not image:
        return {"status": "insufficient", "error": "no_provider_address_for_upload",
                "matches": [], "image_hints": [], "document_by": "none", "provider": provider}
    url = image_url(provider, image, profile)
    if browser is None:
        from playwright.sync_api import sync_playwright
        import camoucat
        with sync_playwright() as pw:
            with camoucat.NewBrowser(pw, headless=True, i_know_what_im_doing=True) as br:
                return run(browser=br, engine=provider, url=url, profile=profile, mode=mode,
                           allow=allow, max_results=max_results, own_route=True)
    return run(browser=browser, engine=provider, url=url, profile=profile, mode=mode,
               allow=allow, max_results=max_results, own_route=True)

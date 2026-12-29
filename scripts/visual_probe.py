"""Live probe used by the dev listener, reading only the dev checkout. Answers are counts,
statuses and timings - no provider text. Profile isolation is kept: the browser is served
through the existing broker path and never fetches on its own beyond the state the provider
issued, with a spoofed fingerprint because a plain client is refused.
"""
import base64
import os
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from tethys_search import fetch_policy as policy
from tethys_search.fetch_transport import Transport, Budget, MAX_BODY
from tethys_search.fetch_filters import validate_allow, DOMAINS
from tethys_quality.pool_cache import pool_for
from tethys_evidence import bing_visual as bv, google_serp as gs, lens as lg
from tethys_evidence.visual_exec import (BING_ROW_SELECTOR, LENS_ROW_SELECTOR, bing_form_page,
                                         lens_tab_page, same_session_resolver)

PROFILE = os.environ.get("TETHYS_DEV_PROFILE", "standard")
DNS = os.environ.get("TETHYS_DNS", "9.9.9.9")
ALLOW = validate_allow([])
WORK = os.environ.get("TETHYS_PROBE_WORK", "/tmp")
POOL = pool_for(PROFILE)
T = Transport(PROFILE, DNS, domains=DOMAINS, budget=Budget(60), pool=POOL)
RESOLVER = same_session_resolver(lambda u: T.get(u, method="GET", resource="document",
                                                  follow=True, allow=ALLOW, adblock=True,
                                                  limit=MAX_BODY).url)

def encode_bytes(data):
    return base64.b64encode(data).decode("ascii")

def _writer(data):
    path = os.path.join(WORK, "probe-image.bin")
    with open(path, "wb") as handle:
        handle.write(data)
    return path

def _fetch_image(url):
    # Media is never fetched by the browser inside the guard; the bytes reach the form
    # through a file the caller controls.
    return T.get(url, method="GET", resource="document", follow=True, allow=ALLOW,
                 adblock=True, limit=MAX_BODY).body

def read(url):
    started = time.monotonic()
    try:
        reply = T.get(url, method="GET", resource="document", follow=True, allow=ALLOW,
                      adblock=True, limit=MAX_BODY)
    except policy.FetchError as error:
        return {"status": "error", "error": str(error),
                "ms": int((time.monotonic() - started) * 1000),
                "connection": state()}
    result = lg.parse_page(reply.body) if False else None
    body = reply.body
    shell = len(body) == 0
    return {"status": reply.status, "url": reply.url, "bytes": len(body),
            "ms": int((time.monotonic() - started) * 1000),
            "read_state": "shell_needs_execution" if shell else "content_present",
            "connection": {"reused": POOL.reused, "opened": POOL.opened}}

def guard_route(route):
    # Only top-level documents may follow redirects, as the existing broker rule states.
    req = route.request
    try:
        rep = T.get(req.url, method=req.method, resource=req.resource_type,
                    follow=(req.resource_type == "document"), allow=ALLOW, adblock=True,
                    limit=MAX_BODY)
        route.fulfill(status=rep.status,
                     content_type=rep.headers.get("content-type", "text/plain"),
                     body=rep.body)
    except Exception:
        route.abort()


def state():
    return {"reused": POOL.reused, "opened": POOL.opened, "held": len(POOL.connections)}


def search(query, max_results=10):
    started = time.monotonic()
    from camoucat.sync_api import Camoucat
    with Camoucat(headless=True, i_know_what_im_doing=True) as br:
        ctx = br.new_context(service_workers="block", accept_downloads=False,
                             java_script_enabled=True)
        page = ctx.new_page()
        page.route("**/*", guard_route)
        page.goto("https://www.google.com/search?q=" + urllib.parse.quote(query), timeout=45000)
        out = gs.serp_results(page.content(), resolver=RESOLVER, max_results=max_results)
        page.close(); ctx.close()
    return {"status": out["status"], "tokens": out.get("tokens_seen"),
            "rows": len(out["matches"]),
            "resolved": [m["source_url"] for m in out["matches"][:max_results]],
            "ms": int((time.monotonic() - started) * 1000),
            "path": "executed_page", "connection": state()}

def reverse_image(image_url, mode="visual_similarity", provider="google_lens", max_results=10):
    started = time.monotonic()
    data = _fetch_image(image_url)
    from camoucat.sync_api import Camoucat
    with Camoucat(headless=True, i_know_what_im_doing=True) as br:
        if provider == "google_lens":
            out = lens_tab_page(br, data, RESOLVER, _writer, image_url=image_url,
                                mode=mode, max_results=max_results)
        else:
            out = bing_form_page(br, data, RESOLVER, _writer, max_results=max_results)
    return {"status": out.get("status"), "error": out.get("error"),
            "rows": len(out.get("matches", [])),
            "hints": len(out.get("image_hints", [])),
            "path": out.get("path"), "rows_returned": [m["source_url"] for m in out.get("matches", [])][:max_results],
            "ms": int((time.monotonic() - started) * 1000), "connection": state()}

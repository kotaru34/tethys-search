"""Live probe used by the dev listener, reading only the dev checkout. Answers are counts,
statuses and timings - no provider text. Profile isolation is kept: the browser is served
through the existing broker path and never fetches on its own beyond the state the provider
issued, with a spoofed fingerprint because a plain client is refused.
"""
import base64
import os
import secrets
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from tethys_search import fetch_policy as policy
from tethys_search.fetch_extract import extract
from tethys_search.fetch_transport import Transport, Budget, MAX_BODY
from tethys_search.fetch_filters import blocked, validate_allow, DOMAINS
from tethys_quality.pool_cache import pool_for
from tethys_quality import ledger
from tethys_evidence import bing_visual as bv, google_serp as gs, lens as lg
from tethys_evidence import guard
from tethys_evidence import path_choice
from tethys_evidence.visual_exec import (BING_ROW_SELECTOR, LENS_ROW_SELECTOR, bing_form_page,
                                         bing_url_page, lens_tab_page)

PROFILE = os.environ.get("TETHYS_DEV_PROFILE", "standard")
DNS = os.environ.get("TETHYS_DNS", "9.9.9.9")
ALLOW = validate_allow([])
WORK = os.environ.get("TETHYS_PROBE_WORK", "/tmp")
POOL = pool_for(PROFILE)
# A budget is a job, not a service. The broker is one-shot for that reason: its lifetime is
# bounded by the budget it was built with. A listener is long-lived, so a budget taken at
# import time stops answering after that window - measured on the dev instance 2026-12-29,
# where every reverse-image request after the first minute raised deadline. Each request
# carries its own budget; the pool is shared, because connection reuse is what the profile
# was measured for.
def transport(seconds=60):
    return Transport(PROFILE, DNS, domains=DOMAINS, budget=Budget(seconds), pool=POOL)

T = transport()

def encode_bytes(data):
    return base64.b64encode(data).decode("ascii")

def _writer(data):
    # A fixed name can already belong to another account. The probe writes its own file,
    # created by the account that runs it, and never assumes one is writable.
    os.makedirs(WORK, exist_ok=True)
    path = os.path.join(WORK, "probe-image-" + secrets.token_hex(8) + ".bin")
    with open(path, "wb") as handle:
        handle.write(data)
    return path

def fetch_image(url):
    # The media rule exists to stop the browser fetching media inside the guard. The image
    # bytes are taken by the probe itself, so the domain and path policy applies, not the
    # media budget. A document resource is the correct check for an address the probe fetches.
    reason = blocked(url, "document", ALLOW, True, DOMAINS)
    if reason:
        raise policy.FetchError(reason)
    return transport().get(url, method="GET", resource="document", follow=True, allow=ALLOW,
                           adblock=True, limit=MAX_BODY).body

def read(url):
    started = time.monotonic()
    reason = blocked(url, "document", ALLOW, True, DOMAINS)
    if reason:
        return {"status": "blocked", "error": reason, "ms": 0, "connection": state()}
    try:
        reply = transport().get(url, method="GET", resource="document", follow=True, allow=ALLOW,
                                adblock=True, limit=MAX_BODY)
    except policy.FetchError as error:
        return {"status": "error", "error": str(error),
                "ms": int((time.monotonic() - started) * 1000),
                "connection": state()}
    # A generic page read, not a provider parse: a shell is a page that produced nothing
    # parseable, not an empty body.
    result = extract(reply.body, reply.headers.get("content-type", ""), reply.url, PROFILE, "auto", 4000)
    words = len(result.get("markdown", "").split())
    return {"status": reply.status, "url": reply.url, "bytes": len(reply.body),
            "ms": int((time.monotonic() - started) * 1000),
            "text_words": words,
            "read_state": "shell_needs_execution" if not words else "content_present",
            "gate": bool(result.get("challenge_gate")),
            "connection": state()}

def guard_route(session, route):
    """The guard decides; it does not become the client that made the request.

    Corrected from the earlier reading, on measured evidence (2026-12-29): answering a
    top-level document through the injected path removed the rows for Google, while the same
    document continued by the browser's own stack produced them. The fingerprint is produced
    by the browser's stack, so a top-level document is passed through, and only subresources
    are answered through the profile's own path. Refused requests are refused before anything
    is sent. Only top-level documents follow redirects, as the existing broker rule states.
    """
    action, reason = guard.decision(route.request.url, route.request.resource_type, ALLOW,
                                   True, DOMAINS)
    if action == guard.REFUSE:
        route.abort()
        return reason
    if action == guard.PASS:
        route.continue_()
        return None
    try:
        response = session.get(route.request.url,
                               max_redirects=5 if route.request.resource_type == "document" else 0)
        route.fulfill(status=response.status,
                     content_type=response.headers.get("content-type", "text/plain"),
                     body=response.body())
    except Exception:
        route.abort()
        return "request_failed"


def resolver_for(session, profile=PROFILE):
    """One path, not two. The resolver is the guard's: the same session that produced the
    page, and the answer is checked against that profile's own address rules before it is
    returned. A token is never guessed and never decoded through another profile."""
    return guard.resolver(session, profile)


STATE_PATH = os.environ.get("TETHYS_LEDGER", "/var/tmp/pw/ledger-live-standard.json")

def state():
    return {"reused": POOL.reused, "opened": POOL.opened, "held": len(POOL.connections)}


def observations_for(engine, scope):
    """How many times this engine has been observed on this profile. A cause is never named
    from one observation, so the gate reads the count the record already holds."""
    stored = ledger.read(STATE_PATH)
    row = stored.get((PROFILE, scope, engine))
    return int(row.get("observations") or 0) if row else 0


def search(query, max_results=10, observations=None):
    """Plain HTTP first, then the executing path only if the evidence allows it.

    The gate reads the observation count the record holds for this engine; one request cannot
    name a cause. The path recorded is the path that produced the result, and the outcome is
    recorded for the engine that answered.
    """
    started = time.monotonic()
    prior = int(observations or observations_for("google_serp", "search"))
    plain = T_plain(query, max_results)
    # A signal is what the answer actually was, not what was assumed about it. A page that
    # executed nothing is a shell; a page that carried a gate is a gate. Both are shapes a
    # page that executes can answer, so they are recorded as observed.
    signals = []
    if plain.get("challenge"):
        signals.append("challenge_gate")
    if plain["status"] == "insufficient" and not plain.get("challenge"):
        signals.append("no_content_shell")
    # Rows from this request count before the decision: an answer that produced rows is a
    # result and is not replaced by another path.
    rows_now = len(plain["matches"])
    gate, reason = path_choice.choose({"outcome": plain["status"],
                                      "observations": prior + 1 if rows_now == 0 else prior,
                                      "same_exit": True, "signals": signals, "rows": rows_now})
    result = {"status": plain["status"], "tokens": plain.get("tokens_seen"),
            "rows": len(plain["matches"]),
            "resolved": [m["source_url"] for m in plain["matches"][:max_results]],
            "path": "http", "gate": bool(plain.get("challenge")),
            "signals": signals}
    if gate != path_choice.EXECUTING:
        result["cause"] = reason
        result["ms"] = int((time.monotonic() - started) * 1000)
        record_result("google_serp", "search", "http", result["status"], result["ms"],
                     "unsolved" if result["gate"] else "not_challenged", result["rows"])
        return result
    result["escalated"] = reason
    executed = T_executed(query, max_results)
    result.update({"status": executed["status"], "tokens": executed.get("tokens_seen"),
                   "rows": len(executed["matches"]),
                   "resolved": [m["source_url"] for m in executed["matches"][:max_results]],
                   "path": "executed_page"})
    # A gate reached on one path and passed on the other is a pass, not a verdict; both facts
    # stay separate in the record.
    result["challenge_state"] = "solved" if result["rows"] and result["gate"] else (
        "unsolved" if result["gate"] else "not_challenged")
    result["ms"] = int((time.monotonic() - started) * 1000)
    record_result("google_serp", "search", "browser", result["status"], result["ms"],
                  result["challenge_state"], result["rows"])
    return result


def record_result(engine, scope, path, outcome, elapsed_ms, challenge, rows):
    stored = ledger.read(STATE_PATH)
    row = ledger.record(stored, profile=PROFILE, scope=scope, target_name=engine, path=path,
                       outcome="ok" if rows else outcome, elapsed_ms=int(elapsed_ms),
                       challenge=challenge)
    # A row is a result; an outcome that produced rows is recorded as ok, so the two are
    # not merged. The count of rows is kept beside the outcome, not inside it.
    row["rows"] = int(row.get("rows", 0)) + int(rows)
    try:
        ledger.write(stored, STATE_PATH)
    except OSError:
        # A record that cannot be written is not a reason to refuse an answer.
        pass
    return stored


def T_plain(query, max_results=10):
    """Keyless Google text access stays plain HTTP until an observation shows otherwise."""
    from tethys_evidence import google_serp as gs
    try:
        reply = transport().get("https://www.google.com/search?q=" + urllib.parse.quote(query),
                                method="GET", resource="document", follow=True, allow=ALLOW,
                                adblock=True, limit=MAX_BODY)
    except policy.FetchError as error:
        return {"status": ledger_reason(str(error)), "matches": [], "tokens_seen": 0,
                "challenge": False}
    out = gs.serp_results(reply.body, resolver=None, max_results=max_results)
    out["path"] = "http"
    return out


def T_executed(query, max_results=10):
    from camoucat.sync_api import Camoucat
    from tethys_evidence import google_serp as gs
    with Camoucat(headless=True, i_know_what_im_doing=True) as br:
        ctx = br.new_context(service_workers="block", accept_downloads=False,
                             java_script_enabled=True)
        page = ctx.new_page()
        session = ctx.request
        ctx.route("**/*", guard.handler(session, PROFILE, ALLOW, True, DOMAINS))
        resolver = resolver_for(session)
        page.goto("https://www.google.com/search?q=" + urllib.parse.quote(query), timeout=45000)
        try:
            page.wait_for_selector("a[href^='/goto'], a[href^='/url']", timeout=25000)
        except Exception:
            pass
        out = gs.serp_results(page.content(), resolver=resolver, max_results=max_results)
        page.close(); ctx.close()
    out["path"] = "executed_page"
    return out


def reverse_image(image_url, mode="visual_similarity", provider="google_lens", max_results=10):
    started = time.monotonic()
    from camoucat.sync_api import Camoucat
    with Camoucat(headless=True, i_know_what_im_doing=True) as br:
        ctx = br.new_context(service_workers="block", accept_downloads=False,
                             java_script_enabled=True)
        session = ctx.request
        # The guard decides at the point of request; a top-level document is passed through,
        # because the guard is not the client that made it. Measured 2026-12-29.
        ctx.route("**/*", guard.handler(session, PROFILE, ALLOW, True, DOMAINS))
        resolver = resolver_for(session)
        # The path that answers is the provider's URL form. The upload form on this build
        # answers 500 with no token, so bytes are used only when no public address exists.
        if provider == "google_lens":
            # The URL form needs no file, so nothing is written for it. A path is only
            # created when bytes exist.
            out = lens_tab_page(br, bytes(), resolver, lambda data: None, image_url=image_url,
                                mode=mode, max_results=max_results)
        else:
            out = bing_url_page(br, image_url, resolver, max_results=max_results)
        ctx.close()
    return {"status": out.get("status"), "error": out.get("error"),
            "rows": len(out.get("matches", [])),
            "hints": len(out.get("image_hints", [])),
            "path": out.get("path"), "rows_returned": [m["source_url"] for m in out.get("matches", [])][:max_results],
            "ms": int((time.monotonic() - started) * 1000), "connection": state()}

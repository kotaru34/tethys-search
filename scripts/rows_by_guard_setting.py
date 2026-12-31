#!/usr/bin/env python3
"""Which setting produces rows, per engine, on the same exit and the same process.

Three settings, one code path each, all with a spoofed fingerprint:
  none     - the browser's own network stack, nothing intercepted;
  decision - the filter is applied at the point of request, refused requests are aborted,
             accepted requests continue through the browser's own stack;
  fulfill  - every accepted request is answered by the injected session, as the worker's
             broker path does, so the browser has no network of its own.

Each engine is observed through the path that produced rows in this project: the executed
page reached by the provider's own URL form, and for Bing the search-by-image page the page
itself builds. Row counts, status, tokens and timings only. No provider text, no cookies.

Run once on Yuki's exit and once on the dev instance as the worker account. The difference
between the two runs is data about the exit; the difference between settings is data about
the guard.
"""
import os, sys, time, warnings
from pathlib import Path
from urllib.parse import quote
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import visual_probe as probe
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv, google_serp as gs, lens as lg

PUBLIC = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
QUERY = "Proxmox VE ZFS storage documentation"
TARGETS = {
    "google_serp": ("https://www.google.com/search?q=" + quote(QUERY), "a[href^='/goto'], a[href^='/url']"),
    "bing_visual": ("https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=" + quote(PUBLIC),
                    ".iusc, .mcard, li.b_algo"),
    "google_lens": ("https://lens.google.com/v3/upload?url=" + quote(PUBLIC), ".YxbOwd, a.LBcIee, .vEWxFf"),
}
SETTINGS = ("none", "decision", "fulfill")

def parse(engine, html, resolver):
    if engine == "google_serp":
        out = gs.serp_results(html, resolver=resolver, max_results=10)
    elif engine == "bing_visual":
        out = bv.page_results(html, resolver=resolver, max_results=10)
    else:
        parser = lg.parse_page(html.encode("utf-8", "replace"))
        out = lg.normalize(parser, "visual_similarity", False, probe.PROFILE, resolver)
    return out

def run(engine, setting):
    url, selector = TARGETS[engine]
    served, aborted = [0], [0]
    started = time.monotonic()
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            session = ctx.request
            resolver = probe.resolver_for(session)
            if setting != "none":
                def handler(route):
                    req = route.request
                    reason = probe.blocked(req.url, req.resource_type, probe.ALLOW, True, probe.DOMAINS)
                    if reason:
                        aborted[0] += 1
                        route.abort()
                        return
                    if setting == "decision":
                        served[0] += 1
                        route.continue_()
                        return
                    served[0] += 1
                    try:
                        response = session.get(req.url, max_redirects=5 if req.resource_type == "document" else 0)
                        route.fulfill(status=response.status,
                                     content_type=response.headers.get("content-type", "text/plain"),
                                     body=response.body())
                    except Exception:
                        route.abort()
                page.route("**/*", handler)
            try:
                page.goto(url, timeout=45000)
            except Exception as exc:
                return {"engine": engine, "setting": setting, "error": str(exc)[:50], "rows": 0}
            try:
                page.wait_for_selector(selector, timeout=25000)
            except Exception:
                pass
            try:
                out = parse(engine, page.content(), resolver)
            except Exception as exc:
                out = {"status": str(exc), "matches": []}
            result = {"engine": engine, "setting": setting, "status": out["status"],
                      "rows": len(out["matches"]),
                      "served_through_handler": served[0], "aborted_by_filter": aborted[0],
                      "ms": int((time.monotonic() - started) * 1000)}
            ctx.close()
            return result

if __name__ == "__main__":
    for engine in TARGETS:
        for setting in SETTINGS:
            print(run(engine, setting), flush=True)

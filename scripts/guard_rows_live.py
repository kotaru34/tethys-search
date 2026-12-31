#!/usr/bin/env python3
"""The guard as the worker applies it, live: rows through the corrected path. Same engine,
same code path, same exit, two settings, one process: the guard that passes a top-level
document through, and the guard that answered it before the correction.

The same fixture image and the same query are used for both, so the difference is the guard,
not the target. Counts only, no provider text, no cookies.
"""
import os, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
import visual_probe as probe
from tethys_evidence import guard
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv, google_serp as gs, lens as lg

IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
QUERY = "Proxmox VE ZFS storage documentation"
PUBLIC = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
TARGETS = {"google_serp": ("https://www.google.com/search?q=" + probe.urllib.parse.quote(QUERY),
                          "a[href^='/goto'], a[href^='/url']"),
           "bing_visual": ("https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=" +
                           probe.urllib.parse.quote(PUBLIC), ".iusc, .mcard, li.b_algo"),
           "google_lens": ("https://lens.google.com/v3/upload?url=" + probe.urllib.parse.quote(PUBLIC),
                           ".YxbOwd, a.LBcIee, .vEWxFf")}

def run(engine, mode):
    started = time.monotonic()
    stats = {"passed": 0, "answered": 0, "refused": 0}
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page(); session = ctx.request
            resolver = guard.resolver(session)
            on_route = guard.handler(session)
            if mode == "old_answer_document":
                # The behaviour before the correction: the document is answered too.
                on_route.stats = stats
                def old(route):
                    req = route.request
                    reason = probe.blocked(req.url, req.resource_type, probe.ALLOW, True, probe.DOMAINS)
                    if reason:
                        stats["refused"] += 1
                        route.abort(); return
                    try:
                        r = session.get(req.url, max_redirects=5 if req.resource_type == "document" else 0)
                        route.fulfill(status=r.status, content_type=r.headers.get("content-type", "text/plain"), body=r.body())
                        stats["answered"] += 1
                    except Exception:
                        route.abort()
                on_route = old
            page.route("**/*", on_route)
            url, selector = TARGETS[engine]
            try:
                page.goto(url, timeout=60000)
            except Exception as exc:
                return {"engine": engine, "mode": mode, "error": str(exc)[:50], "rows": 0}
            try:
                page.wait_for_selector(selector, timeout=25000)
            except Exception:
                pass
            html = page.content()
            try:
                if engine == "google_serp":
                    out = gs.serp_results(html, resolver=resolver, max_results=10)
                elif engine == "bing_visual":
                    out = bv.page_results(html, resolver=resolver, max_results=10)
                else:
                    p = lg.parse_page(html.encode("utf-8", "replace"))
                    out = lg.normalize(p, "visual_similarity", False, probe.PROFILE, resolver)
            except Exception as exc:
                out = {"status": str(exc), "matches": []}
            result = {"engine": engine, "mode": mode, "status": out["status"],
                      "rows": len(out["matches"]),
                      "guard_stats": {k: stats.get(k, on_route.stats.get(k, 0)) if mode == "old_answer_document" else on_route.stats.get(k, 0)
                                      for k in ("passed", "answered", "refused")},
                      "ms": int((time.monotonic() - started) * 1000)}
            ctx.close()
            return result

if __name__ == "__main__":
    for engine in TARGETS:
        for mode in ("guard", "old_answer_document"):
            print(run(engine, mode), flush=True)

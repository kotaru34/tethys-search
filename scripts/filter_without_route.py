#!/usr/bin/env python3
"""Can the filter be enforced without the browser's document request changing on the wire?

The worker has no network of its own; its filter is applied at the point of request through
route interception. Two facts are in tension and were never measured together:
  - a tunnel keeps the browser's own stack, so the provider sees the browser; a tunnel cannot
    see request paths, only the host in the CONNECT line, so it can enforce the domain rule
    and not the path rule;
  - registering a route handler answers the document through a different client, which is what
    earlier work reported as breaking the identity.

Settings, same engine, same exit, same query, in one process:
  none              - nothing registered;
  media_only_route  - a handler registered, but documents are passed through and only media
                      resources are refused;
  full_route        - every request is answered through the injected session.

Rows, tokens and unresolved counts only. No provider text, no cookies.
"""
import sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
sys.path.insert(0, str(Path().resolve() / "scripts"))
import visual_probe as probe
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import google_serp as gs, bing_visual as bv, lens as lg

QUERY = "Proxmox VE ZFS storage documentation"
SERP = "https://www.google.com/search?q=" + QUERY.replace(" ", "+")
BING = "https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=https%3A%2F%2Fupload.wikimedia.org%2Fwikipedia%2Fcommons%2F4%2F47%2FNalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
LENS = "https://lens.google.com/v3/upload?url=https%3A%2F%2Fupload.wikimedia.org%2Fwikipedia%2Fcommons%2F4%2F47%2FNalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
SELECTORS = {"google_serp": "a[href^='/goto'], a[href^='/url']",
             "bing_visual": ".iusc, .mcard, li.b_algo",
             "google_lens": ".YxbOwd, a.LBcIee, .vEWxFf"}

def parse(engine, html, resolver):
    if engine == "google_serp":
        return gs.serp_results(html, resolver=resolver, max_results=10)
    if engine == "bing_visual":
        return bv.page_results(html, resolver=resolver, max_results=10)
    parser = lg.parse_page(html.encode("utf-8", "replace"))
    return lg.normalize(parser, "visual_similarity", False, probe.PROFILE, resolver)

def run(engine, setting, pw):
    started = time.monotonic()
    served, refused = [0], [0]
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
                    refused[0] += 1
                    route.abort()
                    return
                if setting == "media_only_route" and req.resource_type == "document":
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
            page.goto({"google_serp": SERP, "bing_visual": BING, "google_lens": LENS}[engine], timeout=60000)
        except Exception as exc:
            return {"engine": engine, "setting": setting, "error": str(exc)[:50], "rows": 0}
        try:
            page.wait_for_selector(SELECTORS[engine], timeout=25000)
        except Exception:
            pass
        try:
            out = parse(engine, page.content(), resolver)
        except Exception as exc:
            out = {"status": str(exc), "matches": []}
        result = {"engine": engine, "setting": setting, "status": out["status"],
                  "rows": len(out["matches"]), "tokens": out.get("tokens_seen", 0),
                  "unresolved": out.get("unresolved_tokens", 0),
                  "served_through_handler": served[0], "refused_by_filter": refused[0],
                  "ms": int((time.monotonic() - started) * 1000)}
        ctx.close()
        return result

if __name__ == "__main__":
    with sync_playwright() as pw:
        for engine in ("google_serp", "bing_visual", "google_lens"):
            for setting in ("none", "media_only_route", "full_route"):
                print(run(engine, setting, pw), flush=True)

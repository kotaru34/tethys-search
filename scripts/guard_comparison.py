#!/usr/bin/env python3
"""Named cause test for the executing path: is the missing row caused by the guard answering
requests, or by the exit?

Three settings, same code path, same image, same process type:
  browser     - the page uses its own network stack, no interception at all;
  filter_only - the filter is applied as a decision at the point of request, nothing is answered;
  guard       - every request is answered through the injected session, as the worker path does.

Rows require the upload, so the upload is performed in every setting. Counts and status only,
no provider text, no cookies. Run on Yuki's exit and on the dev instance; the difference is the answer.
"""
import os, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import visual_probe as probe
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv, lens as lg

BING = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
LENS = "https://lens.google.com"
BING_SEL = ".iusc, .mcard, li.b_algo"
LENS_SEL = ".YxbOwd, a.LBcIee, .vEWxFf"
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
PUBLIC_URL = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
MAX_BYTES = 4 * 1024 * 1024

def count(html, resolver):
    out = {}
    b = bv.page_results(html, resolver=resolver)
    out["bing_rows"] = len(b["matches"]); out["bing_status"] = b["status"]
    try:
        p = lg.parse_page(html.encode("utf-8", "replace"))
        n = lg.normalize(p, "visual_similarity", False, "standard", resolver)
        out["lens_cards"] = p.known_cards; out["lens_rows"] = len(n["matches"]); out["lens_status"] = n["status"]
    except Exception as exc:
        out["lens_parse"] = str(exc)
    return out

def run(mode, target, row_selector, upload):
    served, aborted = [0], [0]
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            session = ctx.request
            resolver = probe.resolver_for(session)
            if mode == "browser":
                page.on("request", lambda r: served.__setitem__(0, served[0] + 1))
            else:
                def decision(route):
                    reason = probe.blocked(route.request.url, route.request.resource_type,
                                          probe.ALLOW, True, probe.DOMAINS)
                    if reason:
                        aborted[0] += 1
                        route.abort()
                        return
                    if mode == "filter_only":
                        served[0] += 1
                        route.continue_()
                        return
                    served[0] += 1
                    try:
                        response = session.get(route.request.url,
                                               max_redirects=5 if route.request.resource_type == "document" else 0)
                        route.fulfill(status=response.status,
                                     content_type=response.headers.get("content-type", "text/plain"),
                                     body=response.body())
                    except Exception:
                        route.abort()
                page.route("**/*", decision)
            try:
                page.goto(target, timeout=45000)
            except Exception as exc:
                return {"mode": mode, "target": target.split("?")[0], "error": str(exc)[:60]}
            if upload:
                field = page.locator("input[type=file]")
                if not field.count():
                    return {"mode": mode, "target": target.split("?")[0], "error": "no_form",
                            "served": served[0], "aborted": aborted[0]}
                field.first.set_input_files(IMAGE)
            try:
                page.wait_for_selector(row_selector, timeout=25000)
            except Exception:
                pass
            page.wait_for_timeout(1500)
            out = count(page.content(), resolver)
            out.update({"mode": mode, "target": target.split("?")[0],
                       "served_through_handler": served[0], "aborted_by_filter": aborted[0]})
            ctx.close()
            return out

if __name__ == "__main__":
    for mode in ("browser", "filter_only", "guard"):
        print(run(mode, BING, BING_SEL, True), flush=True)
        print(run(mode, LENS, LENS_SEL, True), flush=True)

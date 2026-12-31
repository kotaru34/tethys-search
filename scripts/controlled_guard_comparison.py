#!/usr/bin/env python3
"""A controlled comparison, the thing the goal "fewer failed requests" still needs.

One browser, one identity, one exit, one target per engine. Only the setting differs per
observation: the guard that answered the top-level document (the earlier code), and the guard
that passes it through (the code as it is now). Arms alternate inside the same session, so
drift over time is shared by both arms and cannot be attributed to either.

An observation that produced no rows is a failure for that arm. Nothing is claimed from one
observation; a difference is stated only when the two arms were observed the same number of
times.

Counts, statuses and timings only. No provider text, no cookies.
"""
import json, os, sys, time, warnings
from pathlib import Path
from urllib.parse import quote
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import visual_probe as probe
from tethys_evidence import guard, path_choice
from tethys_evidence import bing_visual as bv, google_serp as gs, lens as lg
from playwright.sync_api import sync_playwright
import camoucat

ARM_OLD = "answer_document"
ARM_NEW = "pass_document"
OBS = int(os.environ.get("TETHYS_OBS", "3"))
OUT = os.environ.get("TETHYS_COMPARE_OUT", "/tmp/guard-comparison.json")
PUBLIC = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
QUERY = "Proxmox VE ZFS storage documentation"
ENGINES = ("google_serp", "bing_visual", "google_lens")
TARGETS = {"google_serp": ("https://www.google.com/search?q=" + quote(QUERY),
                            "a[href^='/goto'], a[href^='/url']"),
           "bing_visual": ("https://www.bing.com/images/search?view=detailv2&iss=sbi&imgurl=" + quote(PUBLIC),
                           ".iusc, .mcard, li.b_algo"),
           "google_lens": ("https://lens.google.com/v3/upload?url=" + quote(PUBLIC),
                           ".YxbOwd, a.LBcIee, .vEWxFf")}

def parse(engine, html, resolver):
    if engine == "google_serp":
        return gs.serp_results(html, resolver=resolver, max_results=10)
    if engine == "bing_visual":
        return bv.page_results(html, resolver=resolver, max_results=10)
    try:
        parser = lg.parse_page(html.encode("utf-8", "replace"))
    except Exception as exc:
        return {"status": probe.ledger.reason(str(exc)), "matches": []}
    return lg.normalize(parser, "visual_similarity", False, probe.PROFILE, resolver)

def main():
    results = []
    current = {"arm": ARM_OLD}
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows", i_know_what_im_doing=True) as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            session = ctx.request
            resolver = guard.resolver(session, probe.PROFILE)

            def on_route(route):
                action, reason = guard.decision(route.request.url, route.request.resource_type,
                                                probe.ALLOW, True, probe.DOMAINS)
                if action == guard.REFUSE:
                    route.abort()
                    return
                    return
                if current["arm"] == ARM_NEW and action == guard.PASS:
                    route.continue_()
                    return
                try:
                    response = session.get(route.request.url,
                                          max_redirects=5 if route.request.resource_type == "document" else 0)
                    route.fulfill(status=response.status,
                                 content_type=response.headers.get("content-type", "text/plain"),
                                 body=response.body())
                except Exception:
                    route.abort()

            page.route("**/*", on_route)
            for i in range(OBS):
                for engine in ENGINES:
                    # Alternate so both arms see the same position in the sequence.
                    current["arm"] = ARM_OLD if (i % 2 == 0) else ARM_NEW
                    url, selector = TARGETS[engine]
                    started = time.monotonic()
                    try:
                        page.goto(url, timeout=60000)
                    except Exception as exc:
                        results.append({"engine": engine, "arm": current["arm"],
                                        "error": str(exc)[:60], "rows": 0,
                                        "ms": int((time.monotonic() - started) * 1000)})
                        continue
                    try:
                        page.wait_for_selector(selector, timeout=25000)
                    except Exception:
                        pass
                    out = parse(engine, page.content(), resolver)
                    results.append({"engine": engine, "arm": current["arm"], "status": out["status"],
                                    "rows": len(out["matches"]),
                                    "ms": int((time.monotonic() - started) * 1000)})
                    time.sleep(1)
            ctx.close()
    summary = {}
    for r in results:
        key = (r["engine"], r["arm"])
        row = summary.setdefault(key, {"observations": 0, "failures": 0, "rows": 0})
        row["observations"] += 1
        row["rows"] += r["rows"]
        if r["rows"] == 0:
            row["failures"] += 1
    print(json.dumps({"results": results, "summary": summary,
                      "exit": os.environ.get("TETHYS_RUN_LABEL", "unlabelled"),
                      "observations_per_arm": OBS}, sort_keys=True, indent=1))
    Path(OUT).write_text(json.dumps({"results": results, "summary": summary,
                                     "observations_per_arm": OBS}, sort_keys=True))
    return 0

if __name__ == "__main__":
    sys.exit(main())

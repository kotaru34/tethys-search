#!/usr/bin/env python3
"""Rows or no rows, recorded to the S0 ledger per engine, through the executing path with a
spoofed fingerprint. One engine per observation so an outcome belongs to that engine.

Records three facts the ledger keeps apart: the outcome, which path produced it, and whether a
widget challenge was solved or merely reached. A widget that is present but not answered is
not a pass. A row is a row; a status is not a result.

Counts, statuses, engine names and timings only. No provider text, no cookies, no query bodies.
Run with the worker venv on the dev instance (the worker path, guard applied at the point of
request) and on Yuki's exit; the difference between the two is data, not an assumption.
"""
import os, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
import visual_probe as probe
from tethys_quality import ledger
from playwright.sync_api import sync_playwright
import camoucat

PROFILE = probe.PROFILE
STATE = os.environ.get("TETHYS_LEDGER", "/tmp/ledger-rows-standard.json")
OBSERVATIONS = int(os.environ.get("TETHYS_OBS", "4"))
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
PUBLIC_URL = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
QUERY = "Proxmox VE ZFS storage documentation"
BING_SEL = ".iusc, .mcard, li.b_algo"
LENS_SEL = ".YxbOwd, a.LBcIee, .vEWxFf"
CHALLENGE_SELECTORS = ("#recaptcha-anchor", "input[name='recaptcha-accept']",
                       "textarea[name='g-recaptcha-response']")

def widget_pass(page):
    """The widget lives in a frame; a page-level locator does not reach it. Returns
    (present, answered) from what the page actually carried, never from a click alone."""
    present = False
    for frame in page.frames:
        for sel in CHALLENGE_SELECTORS:
            try:
                loc = frame.locator(sel)
                if not loc.count():
                    continue
                present = True
                if sel.startswith("textarea"):
                    if loc.first.input_value():
                        return True, True
                    continue
                loc.first.click(timeout=5000)
                # An answer is the token the widget carries afterwards, not the click itself.
                for _ in range(20):
                    try:
                        token = frame.locator("textarea[name='g-recaptcha-response']").first.input_value()
                    except Exception:
                        token = ""
                    if token:
                        return True, True
                    time.sleep(0.5)
            except Exception:
                pass
    return present, False

def observe(engine, page, session, resolver):
    started = time.monotonic()
    if engine == "google_serp":
        page.goto("https://www.google.com/search?q=" + QUERY.replace(" ", "+") + "&hl=en&num=10",
                  timeout=45000)
        try:
            page.wait_for_selector("a[href^='/goto'], a[href^='/url']", timeout=25000)
        except Exception:
            pass
        from tethys_evidence import google_serp as gs
        out = gs.serp_results(page.content(), resolver=resolver, max_results=10)
    elif engine == "bing_visual":
        page.goto("https://www.bing.com/images/search?view=detailv2&iss=sbiupload", timeout=45000)
        field = page.locator("input[type=file]")
        if not field.count():
            return {"engine": engine, "outcome": "insufficient", "error": "no_upload_form",
                    "rows": 0, "ms": int((time.monotonic() - started) * 1000), "present": False,
                    "answered": False}
        field.first.set_input_files(IMAGE)
        try:
            page.wait_for_selector(BING_SEL, timeout=25000)
        except Exception:
            pass
        from tethys_evidence import bing_visual as bv
        out = bv.page_results(page.content(), resolver=resolver, max_results=10)
    else:
        page.goto("https://lens.google.com", timeout=45000)
        field = page.locator("input[type=file]")
        if field.count():
            field.first.set_input_files(IMAGE)
        else:
            page.goto("https://lens.google.com/v3/upload?url=" + probe.urllib.parse.quote(PUBLIC_URL),
                      timeout=45000)
        present, answered = widget_pass(page)
        try:
            page.wait_for_selector(LENS_SEL, timeout=25000)
        except Exception:
            pass
        from tethys_evidence import lens as lg
        try:
            parser = lg.parse_page(page.content().encode("utf-8", "replace"))
            out = lg.normalize(parser, "visual_similarity", False, PROFILE, resolver)
        except Exception as exc:
            out = {"status": ledger.reason(str(exc)), "matches": []}
        return {"engine": engine, "outcome": out["status"], "rows": len(out["matches"]),
                "ms": int((time.monotonic() - started) * 1000), "present": present,
                "answered": answered}
    return {"engine": engine, "outcome": out["status"], "rows": len(out["matches"]),
            "ms": int((time.monotonic() - started) * 1000), "present": False, "answered": False}

def main():
    # A fresh run writes its own observations; earlier rows in the same file are not
    # merged into this one, so a run is comparable only against a run of the same shape.
    state = {}
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            session = ctx.request
            resolver = probe.resolver_for(session)
            for engine in ("google_serp", "bing_visual", "google_lens"):
                for i in range(OBSERVATIONS):
                    obs = observe(engine, page, session, resolver)
                    challenge = "solved" if obs["answered"] else (
                        "unsolved" if obs["present"] else "not_challenged")
                    # A row is the result. An outcome that produced rows is recorded as ok,
                    # whatever status the parser carried, so the two are not merged.
                    outcome = "ok" if obs["rows"] else obs["outcome"]
                    row = ledger.record(state, profile=PROFILE, scope="reverse_image" if engine != "google_serp" else "search",
                                       target_name=engine, path="browser", outcome=outcome,
                                       elapsed_ms=obs["ms"], challenge=challenge)
                    print({"observation": i + 1, "engine": engine, "outcome": outcome,
                           "parser_status": obs["outcome"], "rows": obs["rows"],
                           "widget_present": obs["present"], "widget_answered": obs["answered"],
                           "ms": obs["ms"], "error": obs.get("error")}, flush=True)
            ctx.close()
    path = ledger.write(state, STATE)
    print("ledger:", path)
    for row in ledger.summary(state, scope="search") + ledger.summary(state, scope="reverse_image"):
        print(row["target"], row["observations"], row["by_outcome"], row["by_challenge"],
              row["mean_ms"], "ms")
    return 0

if __name__ == "__main__":
    sys.exit(main())

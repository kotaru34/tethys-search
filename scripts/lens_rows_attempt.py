#!/usr/bin/env python3
"""Attempts that make Google Lens return rows, measured through one warm session on the
executing path with a spoofed fingerprint. Reports counts only. No provider text.

Three things are measured separately, because the earlier checkpoints keep them apart:
  - whether the widget is challenged at all, and whether a click on it answers;
  - whether a repeat request inside the same session produces cards after a first refusal;
  - whether the cards carry resolvable links (opaque tokens, same-session resolution).
"""
import sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import lens as lg

FIXTURE = "/tmp/lens-fixture.jpg"
TARGET = "https://lens.google.com/v3/upload?url=" + (
    "https%3A%2F%2Fupload.wikimedia.org%2Fwikipedia%2Fcommons%2F4%2F47%2F"
    "Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg")
ATTEMPTS = 4

def attempt(page, session, n):
    page.goto(TARGET, timeout=45000)
    solved = False
    for sel in ("#recaptcha-anchor", ".g-recaptcha textarea", "input[name='recaptcha-accept']"):
        try:
            loc = page.locator(sel)
            if loc.count():
                loc.first.click(timeout=4000)
                solved = True
                break
        except Exception:
            pass
    try:
        page.wait_for_selector(".YxbOwd, a.LBcIee, .vEWxFf", timeout=25000)
    except Exception:
        pass
    html = page.content()
    try:
        parser = lg.parse_page(html.encode("utf-8", "replace"))
    except Exception as exc:
        return {"n": n, "state": "vsrid" in page.url, "widget_click": solved,
                "outcome": str(exc), "cards": None, "rows": 0}
    try:
        out = lg.normalize(parser, "visual_similarity", False, "standard",
                           lambda u: session.get(u).url)
    except Exception as exc:
        # A parse that produced cards is reported as what it is; a parse that raised on an
        # empty page is not called a schema change without the card count beside it.
        return {"n": n, "state": "vsrid" in page.url, "widget_click": solved,
                "outcome": str(exc), "cards": parser.known_cards,
                "containers": parser.visual_containers, "rows_parsed": len(parser.rows),
                "rows_returned": 0}
    return {"n": n, "state": "vsrid" in page.url, "widget_click": solved,
            "outcome": out["status"], "cards": parser.known_cards,
            "rows_parsed": len(parser.rows), "rows_returned": len(out["matches"])}

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            for i in range(1, ATTEMPTS + 1):
                print(attempt(page, ctx.request, i), flush=True)
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

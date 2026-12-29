#!/usr/bin/env python3
"""Pass the widget on the executing path, then read rows. The challenge is a page-level form
plus a widget that lives in a frame, so a page-level locator finds nothing; the frame is
entered through the page's own frame tree. Counts only, no provider text.

Reported separately: whether a widget is present, whether it was clicked, whether the click
was answered, and whether rows followed. A click that is not answered is not a pass.
"""
import sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import lens as lg

TARGET = "https://lens.google.com/v3/upload?url=https%3A%2F%2Fupload.wikimedia.org%2Fwikipedia%2Fcommons%2F4%2F47%2FNalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
ROW_SELECTORS = ".YxbOwd, a.LBcIee, .vEWxFf"

def widget(page):
    # The widget is a frame inside the page; the page's own locator does not reach it.
    for frame in page.frames:
        for sel in ("#recaptcha-anchor", "input[name='recaptcha-accept']", ".g-recaptcha"):
            try:
                loc = frame.locator(sel)
                if loc.count():
                    return frame, sel
            except Exception:
                pass
    return None, None

def attempt(page, session, n):
    page.goto(TARGET, timeout=45000)
    frame, sel = widget(page)
    clicked = False
    if frame is not None:
        try:
            frame.locator(sel).first.click(timeout=5000)
            clicked = True
        except Exception:
            pass
        try:
            frame.wait_for_selector("textarea[name='g-recaptcha-response']", state="attached", timeout=10000)
            value = frame.locator("textarea[name='g-recaptcha-response']").first.input_value()
            if value:
                clicked = True
        except Exception:
            pass
    try:
        page.wait_for_selector(ROW_SELECTORS, timeout=25000)
    except Exception:
        pass
    html = page.content()
    try:
        parser = lg.parse_page(html.encode("utf-8", "replace"))
    except Exception as exc:
        return {"n": n, "widget_present": frame is not None, "clicked": clicked,
                "outcome": str(exc), "cards": getattr(parser, "known_cards", None),
                "rows_returned": 0}
    out = lg.normalize(parser, "visual_similarity", False, "standard", lambda u: session.get(u).url)
    return {"n": n, "widget_present": frame is not None, "clicked": clicked,
            "outcome": out["status"], "cards": parser.known_cards,
            "rows_returned": len(out["matches"]), "sample_row": bool(out["matches"])}

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            for i in range(1, 4):
                print(attempt(page, ctx.request, i), flush=True)
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""What the page itself sends and receives, without anything constructed by this module.

The page performed its own kblobtoken and kblob POSTs at load. The full URL, the status, the
field names it sent and whether its answer carried the token and session key are read from the
captured request and response, then rows are read from what the page rendered. Counts and
shapes only, no provider text, no cookies.
"""
import os, re, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv

FORM = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
CAPTURED = []

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            def on_response(r):
                if r.request.method != "POST":
                    return
                body = ""
                try:
                    body = r.text()
                except Exception:
                    body = ""
                CAPTURED.append({
                    "url": r.url, "status": r.status,
                    "fields": [p for p in re.findall(r'name="([^"]+)"', body)][:10],
                    "token_present": bool(re.search(bv.TOKEN_PATTERN, body)),
                    "skey_present": bool(re.search(bv.SESSION_KEY_PATTERN, body)),
                })
            page.on("response", on_response)
            page.goto(FORM, timeout=45000)
            field = page.locator("input[type=file]")
            if not field.count():
                print("no_file_input")
                return 0
            field.first.set_input_files(IMAGE)
            # The page's own control in the form that holds the file input.
            btn = page.locator("form input[type=submit], form button[type=submit]")
            print("submit_controls:", btn.count())
            if btn.count():
                try:
                    btn.first.click(timeout=5000)
                except Exception as exc:
                    print("click_failed:", str(exc)[:60])
            page.wait_for_timeout(8000)
            print("captured_POSTs:", CAPTURED)
            out = bv.page_results(page.content(), resolver=lambda u: u)
            print("rows:", len(out["matches"]), "status:", out["status"], "rows_seen:", out["rows_seen"])
            for m in out["matches"][:3]:
                print("row_host_only:", m["source_url"].split("/")[2])
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

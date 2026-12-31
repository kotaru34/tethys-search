#!/usr/bin/env python3
"""The page's own form, on this build, through the browser's own network stack.

The file input is not part of the kblob form on this build: the kblob form carries imgurl,
cbir and imageBin as hidden fields, and the file input belongs to the search form. So the
page fills its own hidden fields through its own handler, and the submission that produces
rows is the page's, not an invented one. This reads what the handler put there, then submits
that form as the page would, and reports whether rows appear.

Counts, statuses, field names and row hosts only. No provider text, no cookies.
"""
import os, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv

FORM = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
POSTS = []

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            page.on("request", lambda r: POSTS.append((r.method, r.url.split("?")[0])) if r.method == "POST" else None)
            page.goto(FORM, timeout=45000)
            file_input = page.locator("input[type=file]")
            if not file_input.count():
                print("no_file_input_on_this_build")
                return 0
            file_input.first.set_input_files(IMAGE)
            # The handler fires on change; a programmatic file set does not submit the form.
            file_input.first.evaluate("el => el.dispatchEvent(new Event('change', {bubbles: true}))")
            page.wait_for_timeout(6000)
            filled = page.evaluate("""() => {
                const f = [...document.querySelectorAll('form')].find(x => (x.getAttribute('action')||'').includes('kblob'));
                if (!f) return null;
                return {action: f.getAttribute('action'),
                        values: Object.fromEntries([...f.querySelectorAll('input')].map(i => [i.name || i.type, (i.value||'').slice(0,40)]))};
            }""")
            print("page_filled_form:", filled)
            print("posts_after_change:", POSTS)
            if not POSTS:
                print("no_upload_request_made_by_the_page")
                return 0
            page.wait_for_selector(".iusc, .mcard, li.b_algo", timeout=25000)
            out = bv.page_results(page.content(), resolver=lambda u: u)
            print("rows:", len(out["matches"]), "status:", out["status"], "rows_seen:", out["rows_seen"])
            for m in out["matches"][:3]:
                print("row_host_only:", m["source_url"].split("/")[2])
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

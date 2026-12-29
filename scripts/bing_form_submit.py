#!/usr/bin/env python3
"""Which step the page actually needs after the file is placed. Rows or no rows, per step,
plus the requests the page sent. Counts, method names, paths and part names only.

The earlier session got one row through the browser form; the same form with the file set and
no further action now sends no upload request at all. A file input is not a submission: the
page's own handler is what submits it. So each step is measured separately.
"""
import os, sys, time, warnings
from collections import Counter
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv

FORM = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
SELECTOR = ".iusc, .mcard, li.b_algo"
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")

def run(step):
    posts, parts = [], Counter()
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            def on_request(r):
                if r.method != "POST":
                    return
                posts.append((r.method, r.url.split("?")[0]))
                data = None
                try:
                    data = r.post_data
                except Exception:
                    data = None
                if data and "Content-Disposition" in data:
                    for line in data.split("\r\n"):
                        if 'name="' in line:
                            parts[line.split('name="')[1].split('"')[0]] += 1
            page.on("request", on_request)
            page.goto(FORM, timeout=45000)
            field = page.locator("input[type=file]")
            if not field.count():
                return {"step": step, "error": "no_form"}
            field.first.set_input_files(IMAGE)
            if step == "files_only":
                pass
            elif step == "submit":
                button = page.locator("button[type=submit], input[type=submit], #sbiSearchButton, .sb_searchbtn")
                if button.count():
                    button.first.click()
                else:
                    return {"step": step, "error": "no_submit_button"}
            elif step == "enter":
                field.first.evaluate("el => el.form && el.form.requestSubmit ? el.form.requestSubmit() : null")
            try:
                page.wait_for_selector(SELECTOR, timeout=25000)
            except Exception:
                pass
            page.wait_for_timeout(2000)
            out = bv.page_results(page.content(), resolver=lambda u: u)
            result = {"step": step, "rows_seen": out["rows_seen"], "status": out["status"],
                      "upload_posts": [p for p in posts if "kblob" in p[1]],
                      "all_post_count": len(posts), "part_names": dict(parts)}
            ctx.close()
            return result

if __name__ == "__main__":
    for step in ("files_only", "submit", "enter"):
        print(run(step), flush=True)

#!/usr/bin/env python3
"""Read the page's own upload form as it exists on this build, then submit it the way the page
does. Reported: form action, method, field names, the control the page uses, and whether the
page sends the upload after the file is placed. No provider text, no cookies.
"""
import os, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
from playwright.sync_api import sync_playwright
import camoucat

FORM = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
POSTS = []

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            page.on("request", lambda r: POSTS.append((r.method, r.url)) if r.method == "POST" else None)
            page.goto(FORM, timeout=45000)
            shape = page.evaluate("""() => {
                const out = [];
                for (const f of document.querySelectorAll('form')) {
                    out.push({action: f.getAttribute('action'), method: (f.getAttribute('method')||'').toLowerCase(),
                              fields: [...f.querySelectorAll('input')].map(i => ({name: i.name, type: i.type}))});
                }
                return out;
            }""")
            print("forms_on_page:", [f for f in shape if f["fields"]])
            field = page.locator("input[type=file]")
            print("file_input_count:", field.count())
            if field.count():
                field.first.set_input_files(IMAGE)
                page.wait_for_timeout(6000)
                print("posts_after_file:", POSTS)
                print("form_used_by_page:", [p for p in POSTS if "kblob" in p[1]])
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

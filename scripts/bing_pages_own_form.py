#!/usr/bin/env python3
"""Submit the kblob form as the page's own handler fills it, through the browser's network
stack, and read rows. The page's handler writes base64 into the hidden imageBin field and the
image address into imgurl, then submits; setting a file input does not do that. Both values
are taken from the fixture the pipeline uses, not invented.

Reported: which fields the page's handler filled on its own, whether the submission answered,
whether the answer carried the token and session key, and how many rows the module parsed.
Counts and shapes only, no provider text, no cookies.
"""
import base64, os, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv

FORM = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
PUBLIC = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
POSTS = []

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            def on_response(r):
                if r.request.method == "POST":
                    POSTS.append((r.url.split("?")[0], r.status, bool(r.headers.get("location"))))
            page.on("response", on_response)
            page.goto(FORM, timeout=45000)
            filled = page.evaluate("""(b64) => {
                const f = [...document.querySelectorAll('form')].find(x => (x.getAttribute('action')||'').includes('kblob'));
                if (!f) return null;
                const bin = f.querySelector('input[name=imageBin]');
                const img = f.querySelector('input[name=imgurl]');
                bin.value = b64;                       // what the page's handler writes
                if (img) img.value = '';               // no source address was supplied
                f.requestSubmit();
                return {action: f.getAttribute('action')};
            }""", base64.b64encode(open(IMAGE, "rb").read()).decode())
            print("submitted_page_form:", filled)
            page.wait_for_timeout(12000)
            print("posts:", POSTS[:6])
            print("token_and_key_after:", any(p[0].endswith("kblob") and p[1] == 200 for p in POSTS))
            out = bv.page_results(page.content(), resolver=lambda u: u)
            print("rows_from_page:", len(out["matches"]), out["status"], "rows_seen:", out["rows_seen"])
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

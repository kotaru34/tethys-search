#!/usr/bin/env python3
"""The upload path for a local file, through the browser's own stack. Rows or no rows.

The page's own handler fills imageBin when a file is chosen; a programmatic file set does not
submit the form, so the handler is fired the way the page fires it. Both shapes the page could
send are tried: base64 as the hidden field carries it, and raw bytes as a multipart part. The
first captured real page sent POST kblobtoken then POST kblob; here the same paths are used as
the page named them, without a query string built by this module.

Counts, statuses, field names, hosts only. No provider text, no cookies.
"""
import base64, json, os, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import bing_visual as bv

FORM = "https://www.bing.com/images/search?view=detailv2&iss=sbiupload"
IMAGE = os.environ.get("TETHYS_TEST_IMAGE", "/tmp/lens-fixture.jpg")
SEL = ".iusc, .mcard, li.b_algo"
POSTS = []

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows", i_know_what_im_doing=True) as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            def on_response(r):
                if r.request.method == "POST":
                    POSTS.append((r.url.split("?")[0], r.status))
            page.on("response", on_response)
            page.goto(FORM, timeout=45000)
            field = page.locator("input[type=file]")
            if not field.count():
                print("no_file_input"); return 0
            field.first.set_input_files(IMAGE)
            field.first.evaluate("el => el.dispatchEvent(new Event('change', {bubbles: true}))")
            page.wait_for_timeout(9000)
            print("after_page_handler:", POSTS)
            b64 = base64.b64encode(open(IMAGE, "rb").read()).decode()
            raw = open(IMAGE, "rb").read()
            for shape, value in (("base64_field", b64), ("raw_bytes_part", None)):
                result = page.evaluate("""async ([b64, rawBase64]) => {
                    const bytes = Uint8Array.from(atob(rawBase64), c => c.charCodeAt(0));
                    const out = {};
                    const mint = await fetch('/images/kblobtoken', {method: 'POST',
                        headers: {'Content-Type': 'application/x-www-form-urlencoded'}, body: 'phase=mint'});
                    out.mint = mint.status;
                    const form = new FormData();
                    form.append('imgurl', '');
                    form.append('cbir', 'sbi');
                    if (b64) form.append('imageBin', b64);
                    else form.append('imageBin', new Blob([bytes], {type: 'image/jpeg'}));
                    const up = await fetch('/images/kblob', {method: 'POST', body: form});
                    out.upload = up.status;
                    const text = await up.text();
                    let skey = null, token = null;
                    for (const m of text.match(/skey=[A-Za-z0-9_-]{8,64}/g) || []) skey = m.split('=')[1];
                    for (const m of text.match(/bcid=[A-Za-z0-9._-]{8,120}/g) || []) token = m.split('=')[1];
                    out.token_present = !!token; out.skey_present = !!skey;
                    if (!token || !skey) return out;
                    const kr = await fetch('/images/api/custom/knowledge?nbl=1&form=VSSERP&skey=' + skey + '&ajaxreq=1', {
                        method: 'POST', headers: {'Content-Type': 'application/json'},
                        body: JSON.stringify({imageInfo: {imageInsightsToken: token, source: 'Gallery'}})});
                    out.knowledge = kr.status;
                    const payload = await kr.json().catch(() => null);
                    out.sections = Object.keys(payload || {});
                    out.rows = ((payload || {}).tags || []).length;
                    return out;
                }""", [value if shape == "base64_field" else "", base64.b64encode(raw).decode()])
                print(shape, result)
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

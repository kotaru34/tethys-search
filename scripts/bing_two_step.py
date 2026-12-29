#!/usr/bin/env python3
"""The captured two-step sequence, made through the browser's own network stack so the
spoofed fingerprint is what the provider sees. Step 1: POST kblobtoken, form-urlencoded,
phase=mint. Step 2: POST kblob, multipart, the fields the page sends. Rows come from the
knowledge answer. Counts and statuses only, no provider text.

Reported separately: whether the page's own handler performs the upload when a file is placed
(programmatic input does not submit a form), and whether the two-step sequence answers.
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

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            posts = []
            page.on("request", lambda r: posts.append((r.method, r.url.split("?")[0])) if r.method == "POST" else None)
            page.goto(FORM, timeout=45000)
            data = open(IMAGE, "rb").read()
            b64 = base64.b64encode(data).decode()
            out = page.evaluate("""async (b64) => {
                const bytes = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
                const mint = await fetch('/images/kblobtoken?iss=sbiupload', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                    body: 'phase=mint'
                });
                const mintText = await mint.text();
                const form = new FormData();
                form.append('imgurl', '');
                form.append('cbir', 'sbi');
                form.append('imageBin', new Blob([bytes], {type: 'image/jpeg'}));
                const up = await fetch('/images/kblob?iss=sbiupload&FORM=SBIIRP&sbisrc=ImgPicker', {method: 'POST', body: form});
                const upText = await up.text();
                let skey = null, token = null;
                for (const m of upText.match(/skey=[A-Za-z0-9_-]{8,64}/g) || []) skey = m.split('=')[1];
                for (const m of upText.match(/bcid=[A-Za-z0-9._-]{8,120}/g) || []) token = m.split('=')[1];
                if (!skey || !token) return {mint_status: mint.status, upload_status: up.status,
                                            token_present: !!token, skey_present: !!skey, rows: 0};
                const kr = await fetch('/images/api/custom/knowledge?nbl=1&form=VSSERP&skey=' + skey + '&q=&ajaxreq=1', {
                    method: 'POST', headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({imageInfo: {imageInsightsToken: token, source: 'Gallery'}})
                });
                const payload = await kr.json();
                return {mint_status: mint.status, upload_status: up.status, knowledge_status: kr.status,
                        token_present: true, skey_present: true,
                        sections: Object.keys(payload || {})};
            }""", b64)
            print("captured_posts_before:", posts)
            print("two_step:", out)
            token = None
            if out.get("token_present"):
                # Rows through the module's own parse, so the measured result is the code's result.
                kr = page.evaluate("""async (skey) => {
                    const r = await fetch('/images/api/custom/knowledge?nbl=1&form=VSSERP&skey=' + skey + '&q=&ajaxreq=1',
                        {method: 'POST', headers: {'Content-Type': 'application/json'},
                         body: JSON.stringify({imageInfo: {imageInsightsToken: window.__t_token, source: 'Gallery'}})});
                    return await r.json();
                }""", out.get("skey") or "")
                parsed = bv.bing_results(kr, "visual_similarity")
                print("rows_through_module:", len(parsed["matches"]), parsed["status"],
                      parsed.get("empty_sections"))
                for m in parsed["matches"][:3]:
                    print("row_host_only:", m["source_url"].split("/")[2])
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

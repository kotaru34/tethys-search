#!/usr/bin/env python3
"""Capture what the executed page actually sends and what shape it carries, then whether rows
appear. Field names come from a captured request; result-block class names come from a real
page, not from the selector list kept in the code. Counts, methods, paths and part names only;
no provider text, no cookies. Standard profile, the caller's own network path.

Run it on Yuki's exit and on the dev instance through the worker venv, and compare.
"""
import re, sys, time, warnings
from pathlib import Path
from collections import Counter
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from tethys_evidence import lens as lg, bing_visual as bv

FIXTURE = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_%2849126638208%29.jpg"
POSTS, PARTS, CLASSES, HREFS, STATE_URLS = [], Counter(), Counter(), Counter(), []

def watch(page):
    def on_request(request):
        if request.method == "POST":
            POSTS.append((request.method, request.url.split("?")[0]))
            data = None
            try:
                data = request.post_data
            except Exception:
                data = None
            if data and "Content-Disposition" in data:
                for line in data.split("\r\n"):
                    if 'name="' in line:
                        PARTS[line.split('name="')[1].split('"')[0]] += 1
    page.on("request", on_request)

def shape(html):
    for tag in re.findall(r'class="([^"]{1,120})"', html)[:4000]:
        for c in tag.split():
            CLASSES[c] += 1
    for href in re.findall(r'href="([^"]{1,600})"', html)[:4000]:
        HREFS[href.split("?")[0] if not href.startswith("/") else href.split("?")[0]] += 1

def rows(page_html, resolver):
    parser = lg.parse_page(page_html.encode("utf-8", "replace"))
    out = lg.normalize(parser, "visual_similarity", False, "standard", resolver)
    return parser, out

def main():
    with sync_playwright() as pw:
        with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page(); session = ctx.request
            watch(page)
            resolver = lg.resolve_token  # through the same client, never guessed
            def resolve(url):
                return session.get(url).url
            page.goto("https://lens.google.com", timeout=45000)
            form = page.locator("input[type=file]")
            print("lens_form_present:", form.count())
            page.goto("https://lens.google.com/v3/upload?url=" + FIXTURE, timeout=45000)
            STATE_URLS.append(page.url.split("&udm")[0])
            try:
                page.wait_for_selector(".YxbOwd, a.LBcIee, .vEWxFf", timeout=25000)
            except Exception:
                pass
            html = page.content()
            shape(html)
            print("lens_state_issued:", "vsrid" in page.url)
            print("lens_top_classes:", [c for c, _ in CLASSES.most_common(12)])
            print("lens_href_shapes:", HREFS.most_common(5))
            try:
                parser, out = rows(html, resolve)
                print("lens_cards:", parser.known_cards, "containers:", parser.visual_containers,
                      "rows_parsed:", len(parser.rows), "rows_returned:", len(out["matches"]),
                      "status:", out["status"])
            except Exception as exc:
                print("lens_parse:", exc)
            CLASSES.clear(); HREFS.clear(); POSTS.clear(); PARTS.clear()
            page.goto("https://www.bing.com/images/search?view=detailv2&iss=sbiupload", timeout=45000)
            bform = page.locator("input[type=file]")
            print("bing_form_present:", bform.count())
            try:
                page.wait_for_selector(".iusc, .mcard, li.b_algo", timeout=25000)
            except Exception:
                pass
            bhtml = page.content()
            shape(bhtml)
            bout = bv.page_results(bhtml, resolver=resolve)
            print("bing_rows:", len(bout["matches"]), "status:", bout["status"],
                  "rows_seen:", bout.get("rows_seen"), "unresolved:", bout.get("unresolved_tokens"))
            print("bing_top_classes:", [c for c, _ in CLASSES.most_common(12)])
            print("captured_POSTs:", POSTS)
            print("captured_part_names:", dict(PARTS))
            ctx.close()
    return 0

if __name__ == "__main__":
    sys.exit(main())

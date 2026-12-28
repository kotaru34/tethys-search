#!/usr/bin/env python3
# Live confirmation for S2 (Google SERP executed page) and S5-prep (Bing Visual).
# Counts, statuses and booleans only, never provider text. The offline tests prove the
# logic; this proves whether a provider answers. Runs through Yuki own network path,
# not through the search instance. Standard profile only.
import re
import sys
import time
import warnings
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tethys_evidence import bing_visual as bv
from tethys_evidence import google_serp as gs
from tethys_evidence.visual_transport import multipart
from curl_cffi import requests
from playwright.sync_api import sync_playwright
try:
    import camoucore.camoucat as camoucat
except ImportError:
    camoucat = None

FIXTURE = "https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg"
QUERY = "Proxmox VE ZFS storage documentation"


def executed_page_html(url, wait_selector=None):
    # Plain chromium is the fallback; the fingerprint path is what was measured to
    # produce result blocks on this exit.
    with sync_playwright() as pw:
        if camoucat is not None:
            with camoucat.NewBrowser(pw, headless="virtual", os="windows") as browser:
                ctx = browser.new_context()
                page = ctx.new_page()
                page.goto(url)
                # Result rows appear after the page settles; a content read at
                # navigation time sees none. The wait is part of the measurement path.
                # Measured 2026-12-28: result rows are rendered lazily. A content read at
                # navigation time sees none, so the row selector is awaited first.
                if wait_selector:
                    try:
                        page.wait_for_selector(wait_selector, timeout=8000)
                    except Exception:
                        pass
                page.wait_for_timeout(1500)
                return page.content(), "fingerprint"
        browser = pw.chromium.launch(headless=True)
        page = browser.new_context(locale="en-US").new_page()
        page.goto(url)
        html = page.content()
        browser.close()
        return html, "plain_chromium"


def google_live():
    def resolver(url):
        with requests.Session(impersonate="chrome") as s:
            return s.get(url, timeout=25).url
    search = "https://www.google.com/search?q=" + QUERY.replace(" ", "+") + "&hl=en&num=10"
    html, path = executed_page_html(search)
    parsed = gs.serp_results(html, resolver=resolver, max_results=5)
    out = {"path": path, "page_bytes": len(html), "status": parsed["status"],
           "tokens_seen": parsed["tokens_seen"], "matches": len(parsed["matches"]),
           "challenge": parsed["challenge"]}
    plain = requests.get(search, impersonate="chrome", timeout=25)
    p2 = gs.serp_results(plain.text)
    out["plain_http"] = {"status": p2["status"], "tokens_seen": p2["tokens_seen"], "challenge": p2["challenge"]}
    return out


def bing_live():
    # The knowledge API is kept as measured data; the page path is the one that produced
    # rows, so both are reported and compared in the same run.
    out = {}
    s = requests.Session(impersonate="chrome")
    page = s.get(bv.search_url(FIXTURE), timeout=25)
    out["search_page"] = {"http": page.status_code, "bytes": len(page.content)}
    token, key = bv.tokens_from_page(page.text)
    out["search_page"]["token_present"] = bool(token)
    out["search_page"]["session_key_present"] = bool(key)
    if token and key:
        kr = bv.knowledge_request(token)
        body, mime = multipart([kr])
        r = s.post(bv.knowledge_url(key, QUERY), data=body, headers={"Content-Type": mime}, timeout=25)
        out["knowledge_with_token"] = {"http": r.status_code, "bytes": len(r.content)}
        try:
            payload = r.json()
        except ValueError:
            payload = None
        parsed = bv.bing_results(payload, "visual_similarity") if payload else {"status": "non_json"}
        out["knowledge_with_token"].update({"parse_status": parsed.get("status"),
                                            "matches": len(parsed.get("matches") or []),
                                            "empty_sections": parsed.get("empty_sections"),
                                            "section_types": sorted({a.get("actionType") for t in (payload.get("tags") or []) for a in (t.get("actions") or []) if isinstance(a, dict)})})
    # Page path: rows owned by their block, tokens resolved through the same session.
    html, path = executed_page_html(bv.search_url(FIXTURE), wait_selector='.b_algo')
    parsed = bv.page_results(html, resolver=lambda u: s.get(u, timeout=25).url, max_results=5)
    out["page_path"] = {"path": path, "rows_seen": parsed["rows_seen"], "status": parsed["status"],
                        "matches": len(parsed["matches"]), "challenge": parsed["challenge"]}
    return out


if __name__ == "__main__":
    t0 = time.time()
    print("GOOGLE", google_live())
    print("BING", bing_live())
    print("seconds", round(time.time() - t0))

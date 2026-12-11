#!/usr/bin/env python3
"""Real Chromium UI, synthetic intercepted origin, zero external requests.
Actual TLS/systemd authorization is covered separately by the ingress fixture.
"""
import base64
import struct
import zlib
import json
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"src"),str(ROOT/"scripts")]
import c003_config
from tethys_remote.ingress import extend_config,family_visual_config
from tethys_quality.browser_capture import audit_har,MAX_HAR

ORIGIN="https://family.example.test"
ASSETS=ROOT/"deploy/family-visual"
base=c003_config.nginx_config("10.0.0.10","10.0.0.11","family.example.test","10.0.0.12")
accepted=extend_config(base,base,"10.0.0.10")
candidate=family_visual_config(accepted,accepted,"family.example.test")
CSP=re.search(r'add_header Content-Security-Policy "([^"]+)" always;',candidate).group(1)

def main():
    received=[]
    external=[]
    page_errors=[]
    deny_next=[False]
    # Standard library-only RGB PNG fixture; no extra browser dependency.
    def chunk(tag,payload):
        return struct.pack(">I",len(payload))+tag+payload+struct.pack(">I",zlib.crc32(tag+payload)&0xffffffff)
    fixture=b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",64,48,8,2,0,0,0))+chunk(b"IDAT",zlib.compress((b"\x00"+b"\x80\x00\x80"*64)*48))+chunk(b"IEND",b"")
    def response(route,status,data):
        route.fulfill(status=status,content_type="application/json",body=json.dumps(data),
                      headers={"Cache-Control":"no-store"})
    def intercept(route):
        req=route.request
        parsed=urlsplit(req.url)
        if parsed.scheme+"://"+parsed.netloc!=ORIGIN:
            external.append(parsed.scheme+"://"+parsed.netloc)
            route.abort()
            return
        assets={"/reverse-image":("index.html","text/html"),"/reverse-image.js":("app.js","application/javascript"),"/reverse-image.css":("app.css","text/css")}
        if parsed.path in assets and req.method=="GET":
            filename,mime=assets[parsed.path]
            route.fulfill(status=200,content_type=mime,body=(ASSETS/filename).read_bytes(),
                          headers={"Content-Security-Policy":CSP,"Referrer-Policy":"no-referrer","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
            return
        if parsed.path not in ("/reverse-image/consent","/reverse-image/search") or req.method!="POST":
            route.fulfill(status=404,body="")
            return
        row=req.post_data_json
        assert set(row)=={"action","session","request"}
        assert re.fullmatch(r"[a-f0-9]{32}",row["session"])
        assert req.headers.get("origin")==ORIGIN
        received.append(row)
        action=row["action"]
        args=row["request"]
        if deny_next[0]:
            deny_next[0]=False
            response(route,429,{"status":"rate_limited"})
        elif action=="attachment_add":
            assert base64.b64decode(args["data_b64"],validate=True)==fixture
            response(route,200,{"status":"ok","attachment_id":"img_"+"a"*32})
        elif action in ("attachment_grant","url_grant"):
            response(route,200,{"status":"ok","consent_id":"grant_"+"b"*32})
        elif action=="attachment_remove":
            response(route,200,{"status":"ok"})
        elif action=="execute":
            if args["mode"]=="anime_scene":
                scene={"provider":"trace.moe","title":"Synthetic anime","source_url":"https://anilist.co/anime/1","anilist_id":1,"episode":2,"similarity":0.93}
                response(route,200,{"status":"ok","matches":[scene|{"from_seconds":65,"to_seconds":66},scene|{"from_seconds":80,"to_seconds":81}]})
            else:
                response(route,200,{"status":"ok","matches":[{"title":"<img src=https://external.example/pixel>","source_url":"https://example.org/reference","evidence":[{"provider":"yandex_cbir"}]}],
                                    "source_evidence":[{"title":"Source fixture","source_url":"https://example.org/source"}],
                                    "image_hints":[{"title":"Hint fixture"}]})
        else:
            response(route,400,{"status":"invalid_request"})
    checks={}
    with tempfile.TemporaryDirectory(prefix="family-har-") as tmp,sync_playwright() as pw:
        har=Path(tmp)/"synthetic.har"
        browser=pw.chromium.launch(headless=True)
        context=browser.new_context(service_workers="block",viewport={"width":1000,"height":800},
                                    record_har_path=str(har),record_har_content="omit")
        context.route("**/*",intercept)
        page=context.new_page()
        page.on("pageerror",lambda e:page_errors.append(str(e)))
        try:
            page.goto(ORIGIN+"/reverse-image",wait_until="networkidle")
            expect(page.locator("h1")).to_have_text("Reverse image search")
            page.locator("#url").fill("https://example.org/public-fixture.jpg")
            page.locator("#use-crop").check()
            page.locator("#crop-right").fill("800")
            page.locator("#crop-bottom").fill("900")
            page.locator("#submit").click()
            expect(page.locator("#status")).to_contain_text("Status: ok")
            expect(page.locator("#submit")).to_be_enabled()
            assert [r["action"] for r in received]==["url_grant","execute"]
            grant,execute=received
            assert grant["session"]==execute["session"]
            assert grant["request"]["crop"]==execute["request"]["crop"]==[0,0,800,900]
            assert grant["request"]["url"]==execute["request"]["url"]=="https://example.org/public-fixture.jpg"
            expect(page.locator("#results")).to_contain_text("<img src=https://external.example/pixel>")
            assert page.locator("#results img").count()==0
            expect(page.get_by_text("Source references",exact=True)).to_be_visible()
            expect(page.get_by_text("Other unverified hints",exact=True)).to_be_visible()
            checks["url_flow_and_crop"]=True
            checks["result_text_not_html"]=True
            received.clear()
            page.locator("#url").fill("")
            page.locator("#file").set_input_files({"name":"fixture.png","mimeType":"image/png","buffer":fixture})
            expect(page.locator("#local-preview")).to_be_visible()
            page.locator("#mode").select_option("anime_scene:trace.moe")
            assert page.locator("#crop-box").evaluate("(el) => el.disabled") is True
            for selector in ("#use-crop","#crop-left","#crop-top","#crop-right","#crop-bottom"):
                expect(page.locator(selector)).to_be_disabled()
            page.locator("#submit").click()
            expect(page.locator("#status")).to_contain_text("Status: ok")
            expect(page.locator("#submit")).to_be_enabled()
            assert [r["action"] for r in received]==["attachment_add","attachment_grant","execute","attachment_remove"]
            assert len({r["session"] for r in received})==1
            assert all("crop" not in r["request"] for r in received)
            assert received[1]["request"]["providers"]==["trace.moe"]
            expect(page.locator("#results li")).to_have_count(2)
            expect(page.locator("#results")).to_contain_text("1:05–1:06")
            expect(page.locator("#results")).to_contain_text("1:20–1:21")
            checks["local_canvas_and_attachment_cleanup"]=True
            checks["distinct_anime_scenes"]=True
            received.clear()
            page.locator("#file").set_input_files([])
            page.locator("#url").fill("https://example.org/public-fixture.jpg")
            deny_next[0]=True
            page.locator("#submit").click()
            expect(page.locator("#status")).to_contain_text("Rate limited")
            expect(page.locator("#submit")).to_be_enabled()
            assert [r["action"] for r in received]==["url_grant"]
            checks["429_no_retry_or_execute"]=True
            assert not page_errors,page_errors
            assert not external,external
            checks["no_external_browser_requests"]=True
        finally:
            context.close()
            browser.close()
        assert 1<=har.stat().st_size<=MAX_HAR
        audit=audit_har(json.loads(har.read_bytes()),ORIGIN)
        assert audit["complete_within_entry_budget"]
        assert audit["same_origin_entries_observed"]>=10,audit
        assert audit["external_or_non_http_entries_observed"]==0,audit
        assert audit["http_status_classes"].get("http_error",0)>=1,audit
        checks["actual_har_aggregate"]=True
        print(json.dumps({"synthetic_browser_capture":audit},sort_keys=True),flush=True)
    print(json.dumps({"status":"passed","checks":checks,"scope":"real Chromium with synthetic intercepted origin; no provider traffic or live browser claim"},sort_keys=True),flush=True)

if __name__=="__main__":
    main()

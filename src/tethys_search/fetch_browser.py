"""Chromium has no external route. Fulfill intercepted requests via the Unix broker."""
import os
from pathlib import Path
import re
import time
from .fetch_policy import FetchError,target
from .fetch_broker import request
from .fetch_filters import blocked,MEDIA

def sandbox_status(browser):
    page=browser.new_page()
    try:
        page.goto("chrome://sandbox",wait_until="domcontentloaded",timeout=6000)
        page.get_by_text("Seccomp-BPF sandbox",exact=True).wait_for(timeout=5000)
        text=page.locator("body").inner_text(timeout=5000)
        # Chromium exposes actual Linux sandbox status, not merely a launch flag.
        normalized=re.sub(r"\s+"," ",text).lower()
        seccomp=bool(re.search(r"seccomp-bpf sandbox\s+yes",normalized))
        pidns=bool(re.search(r"pid namespaces\s+yes",normalized))
        netns=bool(re.search(r"network namespaces\s+yes",normalized))
        if not (seccomp and pidns and netns):
            raise FetchError("chromium_sandbox_unverified")
        return {"seccomp":True,"namespace_or_suid":True,"pid_namespace":True,"network_namespace":True}
    finally:
        page.close()

def render(initial,profile,socket_path,executable=None,timeout_ms=28000):
    from playwright.sync_api import sync_playwright,TimeoutError as PWTimeout
    # Browser only receives final URL and body via offline route.fulfill.
    # Initial redirects have already been checked and resolved by the broker.
    url=target(initial["url"],profile).url
    if initial["http_status"]!=200:
        raise FetchError("render_requires_http_200")
    if initial["headers"].get("content-type","").split(";",1)[0].lower() not in ("text/html","application/xhtml+xml",""):
        raise FetchError("render_requires_html")
    stats={"served":0,"blocked":0,"blocked_by_reason":{},"cache_ttl":initial.get("cache_ttl",0)}
    def record(reason):
        stats["blocked"]+=1
        counts=stats["blocked_by_reason"]
        counts[reason]=counts.get(reason,0)+1
    deadline=time.monotonic()+timeout_ms/1000
    launch_args=["--disable-background-networking","--disable-quic","--disable-sync",
                 "--no-first-run","--disable-default-apps","--disable-dev-shm-usage",
                 "--host-resolver-rules=MAP * ~NOTFOUND","--disable-component-update",
                 "--disable-features=MediaRouter,OptimizationHints,AutofillServerCommunication"]
    with sync_playwright() as pw:
        options={"headless":True,"chromium_sandbox":True,"args":launch_args}
        if executable:
            options["executable_path"]=executable
        browser=pw.chromium.launch(**options)
        try:
            stats["sandbox"]=sandbox_status(browser)
            ctx=browser.new_context(service_workers="block",accept_downloads=False,
                                    java_script_enabled=True,ignore_https_errors=False,
                                    viewport={"width":1280,"height":800})
            seen_initial=False
            try:
                def handler(route):
                    nonlocal seen_initial
                    r=route.request
                    try:
                        if time.monotonic()>=deadline:
                            raise FetchError("deadline")
                        if r.method not in ("GET","HEAD"):
                            raise FetchError("method_blocked")
                        t=target(r.url,profile)
                        resource=r.resource_type
                        if resource in MEDIA:
                            raise FetchError("media_budget")
                        if not seen_initial and resource=="document" and t.url==url:
                            seen_initial=True
                            rep=initial
                        else:
                            # No third-party frame navigation, no second main document.
                            if resource=="document":
                                raise FetchError("navigation_blocked")
                            rep=request(socket_path,t.url,resource,r.method,follow=False)
                        if rep["url"]!=t.url or rep["http_status"] in (301,302,303,307,308):
                            raise FetchError("subresource_redirect_blocked")
                        stats["cache_ttl"]=min(stats["cache_ttl"],rep.get("cache_ttl",0))
                        headers={k:v for k,v in rep["headers"].items() if k!="location"}
                        route.fulfill(status=rep["http_status"],headers=headers,body=rep["body"])
                        stats["served"]+=1
                    except FetchError as exc:
                        record(exc.code)
                        route.abort("blockedbyclient")
                    except Exception:
                        record("resource_failed")
                        route.abort("failed")
                ctx.route("**/*",handler)
                ctx.route_web_socket("**/*",lambda ws:ws.close())
                page=ctx.new_page()
                page.on("popup",lambda p:p.close())
                try:
                    page.goto(url,wait_until="domcontentloaded",timeout=min(timeout_ms,22000))
                except PWTimeout:
                    if not seen_initial:
                        raise FetchError("render_navigation_timeout") from None
                    record("render_navigation_timeout")
                if not seen_initial or target(page.url,profile).url!=url:
                    raise FetchError("render_navigation_blocked")
                # Give ordinary synchronous/short asynchronous scripts a bounded chance.
                page.wait_for_timeout(min(1200,max(0,int((deadline-time.monotonic())*1000))))
                raw=page.evaluate("() => document.documentElement.outerHTML.slice(0, 1000001)")
                if not isinstance(raw,str) or len(raw)>1000000:
                    raise FetchError("render_dom_budget")
                return raw.encode("utf-8"),stats
            finally:
                ctx.close()
        finally:
            browser.close()

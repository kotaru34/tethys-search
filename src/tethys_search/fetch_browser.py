"""Two shapes, stated rather than assumed.

A browser bound to a profile's exit keeps its own resolver and makes the top-level document
through its own stack; that is the shape the providers read as the profile's fingerprint, and it
is the shape that produced rows. A browser in a namespace with no route cannot make a document,
so its requests are fulfilled through the Unix broker, and the result is recorded as answered by
the broker rather than as the executing path.
"""
import os
from pathlib import Path
import re
import time
from .fetch_policy import FetchError,target
from .fetch_broker import request
from .fetch_filters import blocked, MEDIA, DOMAINS
from tethys_evidence import guard
from .fetch_policy import PROFILES

REFUSED, PASSED, ANSWERED = guard.REFUSE, guard.PASS, "answer"


def route_action(bound, url, resource, allow=(), adblock=True, domains=DOMAINS):
    """The guard's decision for one request. A bound browser is the profile's own path, so a
    request is either refused or goes out through its own stack; the guard is never the client.
    An unbound browser has no route, so an accepted subresource is answered through the broker,
    and a top-level document is never answered by another client.

    This is a function rather than a closure so the decision can be tested without a browser."""
    return guard.decision(url, resource, allow, adblock, domains, bound=bound)[0]


def block_reason(url, resource, allow=(), adblock=True, domains=DOMAINS):
    return guard.decision(url, resource, allow, adblock, domains, bound=True)[1]

CACHE_ROOT = "/var/lib/tethys-search-c005-cache"

def launch_arguments(bound=True):
    """The launch arguments for one shape. A bound browser must be able to resolve, so no
    resolver rule is given; the profile's guard restricts what it may reach. An unbound browser
    keeps the no-route rule and is served through the broker."""
    args = ["--disable-background-networking", "--disable-quic", "--disable-sync",
            "--no-first-run", "--disable-default-apps", "--disable-dev-shm-usage",
            "--disable-component-update",
            "--disable-features=MediaRouter,OptimizationHints,AutofillServerCommunication"]
    if not bound:
        args.insert(5, "--host-resolver-rules=MAP * ~NOTFOUND")
    return args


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

def render(initial, profile, socket_path, executable=None, timeout_ms=28000, bound=False,
          allow=(), adblock=True, domains=DOMAINS):
    """A bound render keeps the browser as the client; an unbound render is served through the
    broker. The result says which one it was, so a row is never attributed to a path that did
    not produce it."""
    from playwright.sync_api import sync_playwright,TimeoutError as PWTimeout
    # Browser only receives final URL and body via offline route.fulfill.
    # Initial redirects have already been checked and resolved by the broker.
    url=target(initial["url"],profile).url
    if initial["http_status"]!=200:
        raise FetchError("render_requires_http_200")
    if initial["headers"].get("content-type","").split(";",1)[0].lower() not in ("text/html","application/xhtml+xml",""):
        raise FetchError("render_requires_html")
    stats={"served":0,"passed":0,"blocked":0,"blocked_by_reason":{},"cache_ttl":initial.get("cache_ttl",0),
           "client":"browser" if bound else "broker"}
    def record(reason):
        stats["blocked"]+=1
        counts=stats["blocked_by_reason"]
        counts[reason]=counts.get(reason,0)+1

    def decide(url, resource):
        """One decision path: the same function the tests assert."""
        action = route_action(bound, url, resource, allow, adblock, domains)
        if action == REFUSED:
            record(block_reason(url, resource, allow, adblock, domains))
        elif action == PASSED:
            stats["passed"] += 1
        return action

    deadline=time.monotonic()+timeout_ms/1000
    launch_args=launch_arguments(bound=bound)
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
                        # The guard decides first, at the point of request. A bound browser is the
                        # profile's own path, so an accepted request goes out through its own
                        # stack and the provider reads the profile's client; nothing is answered by
                        # a second client.
                        action,reason=decide(r.url,resource)
                        if action==REFUSED:
                            route.abort("blockedbyclient")
                            return
                        if bound:
                            route.continue_()
                            return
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
                def bound_handler(route):
                    action, reason = decide(route.request.url, route.request.resource_type)
                    if action == REFUSED:
                        route.abort("blockedbyclient")
                        return
                    route.continue_()

                ctx.route("**/*", bound_handler if bound else handler)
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

def job_properties(profile, uid=None, visual=False, bound_exit=None, guard_active=False):
    """The unit properties for one job, stated as a decision.

    A visual job needs the browser to make its own top-level document, because that is what the
    provider reads as the profile's client. A job with no route cannot do that, so the browser is
    bound to the profile's exit instead of being given PrivateNetwork.

    The guard is keyed on the uid that makes requests. A job started with DynamicUser gets a
    different uid on every run, so a guard keyed on the static account uid does not apply to the
    process that is actually connecting: it would reach anything the default policy allows. A bound
    visual job therefore runs as the account uid the guard was written for. If the uid is not
    known, the job is not started, because nothing about its reach could be claimed.

    A non-visual job keeps the existing shape: no route, everything answered through the broker.
    Nothing is claimed here for a profile whose exit is not known.
    """
    if not visual:
        return ["DynamicUser=yes", "SupplementaryGroups=tethys", "PrivateNetwork=yes"]
    if uid is None:
        raise FetchError("no_uid_for_bound_job")
    base = ["User=" + str(int(uid)), "SupplementaryGroups=tethys"]
    if bound_exit:
        return base + ["NetworkNamespacePath=/run/netns/" + bound_exit]
    # The standard profile's exit is the guarded route itself. Without the guard installed for
    # the job's uid, a visual job would have no profile exit and no claim to make.
    if not guard_active:
        raise FetchError("no_bound_exit")
    return base

def job_runtime_paths(profile, home, cache_home):
    """The paths a bound visual job runs with, as measured rather than assumed.

    The browser writes inside its own cache path: it generated a fontconfig file there and a
    root-owned cache refused that write with a permission error for the account the job ran as. So
    the cache must belong to the account that runs the job, not merely be readable, and HOME must
    be a directory that account owns, because the profile directory is created under it.

    A per-account path under the service cache root is the shape that satisfies both. A path
    belonging to another account, or one the job cannot write, is refused here rather than
    discovered later as a permission error inside the browser launch.

    A job with no route is not this shape, so nothing is returned for it.
    """
    if profile not in PROFILES:
        raise FetchError("profile_scope")
    if not isinstance(home, str) or not home.startswith("/run/"):
        raise FetchError("no_writable_home_for_bound_job")
    # The path must be the one for the profile the job runs as, not merely somewhere under the
    # service root. A path belonging to another account is another account's writes.
    if cache_home != CACHE_ROOT + "/" + profile or "/root/" in cache_home:
        raise FetchError("cache_not_writable_by_the_job")
    return {"HOME": home, "XDG_CACHE_HOME": cache_home, "profile": profile}

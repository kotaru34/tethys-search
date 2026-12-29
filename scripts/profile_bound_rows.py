#!/usr/bin/env python3
"""S8, live: a profile-bound executing path, rows or no rows.

The browser is bound to one profile through that profile's transit, and the identity is taken
through the same exit (geoip). The guard for that profile decides at the point of request and
passes the top-level document through, because the guard is not the client. The same target is
then run with the document answered, as the setting that lost rows, so the difference is the
guard and not the profile.

Counts and statuses only. No provider text, no cookies, no addresses. Run through the worker
venv on the dev instance, as the worker account.
"""
import os, sys, time, warnings
from pathlib import Path
from urllib.parse import quote
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src")); sys.path.insert(0, str(ROOT / "scripts"))
import visual_probe as probe
from tethys_evidence import profile_binding as pb, guard, google_serp as gs
from playwright.sync_api import sync_playwright
import camoucat

TRANSIT = {"private": {"profile": "private", "host": os.environ.get("PRIVATE_TRANSIT", "198.19.240.9")},
           "tor": {"profile": "tor", "host": os.environ.get("TOR_TRANSIT", "198.19.240.13")}}
QUERY = "Proxmox VE ZFS storage documentation"
SELECTOR = "a[href^='/goto'], a[href^='/url']"
OBS = int(os.environ.get("TETHYS_OBS", "2"))

def run(pw, profile, mode):
    started = time.monotonic()
    try:
        launch = pb.launch_options(profile, TRANSIT[profile])
    except Exception as exc:
        return {"profile": profile, "mode": mode, "error": "binding:" + str(exc)[:40], "rows": 0}
    kwargs = {"headless": True, "proxy": launch["proxy"], "geoip": True}
    try:
        with camoucat.NewBrowser(pw, **kwargs) as br:
            ctx = br.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page(); session = ctx.request
            on_route = pb.guard_for(profile, session, probe.ALLOW, probe.DOMAINS)
            if mode == "answer_document":
                def answered(route):
                    req = route.request
                    if guard.decision(req.url, req.resource_type, probe.ALLOW, True, probe.DOMAINS)[0] == guard.REFUSE:
                        route.abort(); return
                    try:
                        r = session.get(req.url, max_redirects=5 if req.resource_type == "document" else 0)
                        route.fulfill(status=r.status, content_type=r.headers.get("content-type", "text/plain"), body=r.body())
                    except Exception:
                        route.abort()
                on_route = answered
            page.route("**/*", on_route)
            page.goto("https://www.google.com/search?q=" + quote(QUERY), timeout=60000)
            try:
                page.wait_for_selector(SELECTOR, timeout=25000)
            except Exception:
                pass
            out = gs.serp_results(page.content(), resolver=guard.resolver(session, profile), max_results=10)
            result = {"profile": profile, "mode": mode, "status": out["status"],
                      "rows": len(out["matches"]), "tokens": out["tokens_seen"],
                      "unresolved": out["unresolved_tokens"],
                      "ms": int((time.monotonic() - started) * 1000)}
            ctx.close()
            return result
    except Exception as exc:
        return {"profile": profile, "mode": mode, "error": str(exc)[:70], "rows": 0}

if __name__ == "__main__":
    with sync_playwright() as pw:
        for profile in ("private", "tor"):
            for i in range(OBS):
                print(run(pw, profile, "pass_document"), flush=True)
            print(run(pw, profile, "answer_document"), flush=True)

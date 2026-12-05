#!/usr/bin/env python3
"""C002 live smoke: fixed public queries only, no raw result or secret output."""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8080"
MAX_BODY = 4 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def request(path, fields=None, *, timeout=25):
    data = None if fields is None else urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(BASE + path, data=data)
    with OPENER.open(req, timeout=timeout) as response:
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError("response exceeds smoke limit")
        return response.status, response.headers.get_content_type(), raw


def ready():
    deadline = time.monotonic() + 90
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            status, kind, body = request("/", timeout=min(5, remaining))
            if status == 200 and kind == "text/html" and b"Tethys Search" in body:
                return
        except (OSError, ValueError):
            pass
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(2, remaining))
    raise RuntimeError("HTML readiness failed")


def search(engine=None):
    q = "FreeBSD documentation"
    fields = {"q": q, "format": "json", "language": "en"}
    if engine:
        fields["engines"] = engine
    start = time.monotonic()
    try:
        status, kind, body = request("/search", fields)
        if status != 200 or kind != "application/json":
            raise ValueError("unexpected status or content type")
        obj = json.loads(body)
        if not isinstance(obj, dict):
            raise ValueError("expected JSON object")
        results = obj.get("results")
        if not isinstance(results, list):
            raise ValueError("missing results array")
        valid = [r for r in results if isinstance(r, dict) and r.get("title") and
                 isinstance(r.get("url"), str) and r["url"].startswith(("https://", "http://"))]
        if engine:
            valid = [r for r in valid if r.get("engine") == engine or
                     (isinstance(r.get("engines"), list) and engine in r["engines"])]
        errors = obj.get("unresponsive_engines", [])
        print(json.dumps({"test": engine or "general", "valid_results": len(valid),
                          "unresponsive_count": len(errors) if isinstance(errors, list) else None,
                          "elapsed_ms": round((time.monotonic()-start)*1000),
                          "status": "ok" if valid else "no_results"}), flush=True)
        return bool(valid)
    except (OSError, ValueError) as exc:
        print(json.dumps({"test": engine or "general", "status": "error",
                          "error_type": type(exc).__name__}), flush=True)
        return False


def main():
    try:
        ready()
    except RuntimeError:
        print("HTML_READINESS_FAILED", flush=True)
        return 1
    print("HTML_READY", flush=True)
    general = search()
    outcomes = [search(e) for e in ("google", "bing", "duckduckgo", "brave", "wikipedia")]
    # Provider failures are recorded rather than hidden; at least one must work.
    if not general or not any(outcomes):
        return 1
    print("C002_SEARCH_SMOKE_OK", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())

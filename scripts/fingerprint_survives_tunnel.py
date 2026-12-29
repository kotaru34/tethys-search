#!/usr/bin/env python3
"""Does the fingerprint survive being served through a proxy, or only through the browser's
own stack? This decides how the executing path can be wired into the worker: the worker has no
network of its own, so today the guard answers requests from the broker. If a tunnel keeps the
browser's own stack, the worker can keep profile isolation and still be the client the provider
sees. If only an answer-through-a-different-client path is possible, the row is lost.

Three settings, one engine, same code path, same query, same exit:
  direct         - the browser's own stack, no proxy;
  connect_tunnel - the proxy forwards bytes, TLS stays end to end, so the provider still sees
                   the browser's own stack;
  plain_answer   - the proxy fetches with a plain client, as the broker does today, so the
                   provider sees that client instead.

Tokens are resolved through the same path being tested, never through a different one; a token
left unresolved is not a row. Counts only, no provider text, no cookies.
"""
import os, socket, threading, time, warnings, sys
from pathlib import Path
warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path().resolve() / "src"))
from playwright.sync_api import sync_playwright
import camoucat
from curl_cffi import requests
from tethys_evidence import google_serp as gs

QUERY = "Proxmox VE ZFS storage documentation"
SELECTOR = "a[href^='/goto'], a[href^='/url']"
PORT = int(os.environ.get("TEST_PROXY_PORT", "8137"))
OBSERVATIONS = int(os.environ.get("TETHYS_OBS", "2"))

def handle(conn):
    try:
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = conn.recv(4096)
            if not chunk:
                return
            buf += chunk
        line = buf.split(b"\r\n")[0].decode(errors="replace")
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "CONNECT":
            host, port = parts[1].rsplit(":", 1)
            try:
                up = socket.create_connection((host, int(port)), timeout=45)
            except Exception:
                conn.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
                return
            conn.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
            # Two directions, so the relay must not wait on one while the other is
            # ready. A single-threaded pump here stalls the tunnel; that is a bug in
            # this harness, not a fact about the provider.
            def pump(a, b):
                while True:
                    data = a.recv(65536)
                    if not data:
                        break
                    b.sendall(data)
            t = threading.Thread(target=pump, args=(conn, up), daemon=True)
            t.start()
            pump(up, conn)
            t.join(timeout=5)
            up.close()
        elif len(parts) >= 2:
            # A plain HTTP proxy request: this process fetches with its own client, so the
            # provider sees this client, not the browser.
            try:
                r = requests.get(parts[1], impersonate="chrome", timeout=30)
                body = r.content
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: %d\r\n\r\n" % len(body))
                conn.sendall(body)
            except Exception:
                conn.sendall(b"HTTP/1.1 500 Internal Server Error\r\nContent-Length: 0\r\n\r\n")
    except Exception:
        pass
    finally:
        conn.close()

def serve():
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", PORT))
    s.listen(20)
    def loop():
        while True:
            conn, _ = s.accept()
            threading.Thread(target=handle, args=(conn,), daemon=True).start()
    threading.Thread(target=loop, daemon=True).start()
    return s

def run(setting, pw):
    started = time.monotonic()
    kwargs = {"headless": "virtual", "os": "windows"}
    if setting != "direct":
        kwargs["proxy"] = {"server": "http://127.0.0.1:%d" % PORT}
    try:
        with camoucat.NewBrowser(pw, **kwargs) as browser:
            ctx = browser.new_context(service_workers="block", java_script_enabled=True)
            page = ctx.new_page()
            # The resolver is the same path the page used. Nothing is asked through a
            # different exit here.
            session = ctx.request
            resolver = lambda u: session.get(u).url
            page.goto("https://www.google.com/search?q=" + QUERY.replace(" ", "+"), timeout=60000)
            try:
                page.wait_for_selector(SELECTOR, timeout=25000)
            except Exception:
                pass
            out = gs.serp_results(page.content(), resolver=resolver, max_results=10)
            result = {"setting": setting, "status": out["status"], "rows": len(out["matches"]),
                      "tokens": out["tokens_seen"], "unresolved": out["unresolved_tokens"],
                      "ms": int((time.monotonic() - started) * 1000)}
            ctx.close()
            return result
    except Exception as exc:
        return {"setting": setting, "error": str(exc)[:80], "rows": 0}

if __name__ == "__main__":
    serve()
    with sync_playwright() as pw:
        for setting in ("direct", "connect_tunnel", "plain_answer"):
            for i in range(OBSERVATIONS):
                r = run(setting, pw)
                r["observation"] = i + 1
                print(r, flush=True)

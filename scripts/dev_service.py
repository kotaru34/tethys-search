#!/usr/bin/env python3
"""Dev listener on its own port, reading only the dev checkout. Production is not touched.

Loopback plus one named peer: the laptop address is the only external peer accepted. Nothing
else is exposed. Each request reports what the code actually decided - which path produced the
result, whether a connection was reused, whether a page was a shell needing execution. Counts
and statuses only, no provider text.
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs

import pathlib

SRC = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC / "src"))
sys.path.insert(0, str(SRC / "scripts"))

from tethys_search import fetch_policy as policy
from tethys_search.fetch_extract import extract
from tethys_search.fetch_transport import Budget, Transport
from tethys_quality.pool_cache import ConnectionPool
import visual_probe as probe

PORT = int(os.environ.get("TETHYS_DEV_PORT", "32800"))
ALLOWED = {"127.0.0.1", "::1", os.environ.get("TETHYS_DEV_PEER", "10.169.0.44")}
POOL = ConnectionPool()
PROFILE = "standard"
DNS = os.environ.get("TETHYS_DNS", "9.9.9.9")


def peer(host):
    return host in ALLOWED


def read(url, limit=120000):
    started = time.monotonic()
    t = Transport(PROFILE, DNS, budget=Budget(30), pool=POOL)
    try:
        reply = t.get(url, limit=limit)
    except policy.FetchError as error:
        return {"status": "error", "error": str(error), "ms": int((time.monotonic() - started) * 1000),
                "connection": {"reused": POOL.reused, "opened": POOL.opened}}
    # A plain read is reported as what it is: a shell needs execution, and execution is a
    # different fact from access success.
    result = extract(reply.body, reply.headers.get("content-type", ""), reply.url, PROFILE, "auto", 12000)
    rows = [w for w in result.get("warnings", [])]
    shell = bool(result.get("challenge_gate")) or not result.get("markdown", "").strip()
    return {
        "status": reply.status,
        "url": reply.url,
        "bytes": len(reply.body),
        "ms": int((time.monotonic() - started) * 1000),
        "text_words": len(result.get("markdown", "").split()),
        "read_state": "shell_needs_execution" if shell else "text_present",
        "gate": bool(result.get("challenge_gate")),
        "connection": {"reused": POOL.reused, "opened": POOL.opened},
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_json(self, payload, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        body = json.dumps(payload, ensure_ascii=True, allow_nan=False,
                         separators=(",", ":")).encode()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_request(self):
        # The peer is checked first. A refused peer causes no request to the network.
        if not peer(self.client_address[0]):
            return self.send_json({"status": "refused", "error": "peer_not_allowed"}, 403)
        path = urlsplit(self.path).path
        if path == "/health":
            return self.send_json({"status": "ok", "profile": PROFILE,
                                   "connection": {"reused": POOL.reused, "opened": POOL.opened,
                                                  "held": len(POOL.connections)},
                                   "allowed_peers": sorted(ALLOWED)})
        if path == "/read":
            values = parse_qs(urlsplit(self.path).query, max_num_fields=5)
            url = values.get("url", [""])[0]
            if not url:
                return self.send_json({"status": "invalid_request", "error": "url_required"})
            return self.send_json(read(url))
        if path in ("/search", "/reverse-image"):
            values = parse_qs(urlsplit(self.path).query, max_num_fields=5)
            if path == "/search":
                query = values.get("q", [""])[0]
                if not query:
                    return self.send_json({"status": "invalid_request", "error": "query_required"})
                return self.send_json(probe.search(query))
            image = values.get("url", [""])[0]
            if not image:
                return self.send_json({"status": "invalid_request", "error": "image_url_required"})
            provider = values.get("provider", ["google_lens"])[0]
            if provider not in ("google_lens", "bing_visual"):
                # The other providers have their own paths; this listener does not invent one.
                return self.send_json({"status": "unsupported", "error": "provider_not_in_probe",
                                       "provider": provider})
            mode = values.get("mode", ["visual_similarity"])[0]
            if mode not in ("visual_similarity", "product", "duplicate"):
                return self.send_json({"status": "invalid_request", "error": "invalid_visual_mode"})
            return self.send_json(probe.reverse_image(image, mode, provider))
        return self.send_json({"status": "invalid_request", "error": "unknown_path"}, 404)

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        # The gate is applied first here too.
        if not peer(self.client_address[0]):
            return self.send_json({"status": "refused", "error": "peer_not_allowed"}, 403)
        self.send_json({"status": "invalid_request", "error": "get_only"}, 405)

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"dev listener on {PORT}, peers: {sorted(ALLOWED)}", flush=True)
    try:
        server.serve_forever()
    finally:
        POOL.close()

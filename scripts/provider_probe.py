#!/usr/bin/env python3
"""C002 provider comparison: fixed public queries, no live configuration changes."""
import argparse
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import pwd
import re
import socket
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import c002 as base

RECEIPT = Path("/var/lib/tethys-search/acceptance/C002P.json")
DDGS_VERSION = "9.16.1"
DDGS_WHEEL_SHA256 = "9ac0b3c19d865a9bfbf7bc7cc8090bd43d1e7adfb083a017bbece360a22e21b6"
QUERIES = ("FreeBSD documentation", "Debian security updates")
BACKENDS = ("google", "duckduckgo")
NATIVE = ("google", "duckduckgo", "duckduckgo web", "wikipedia")
HOSTS = ("www.google.com", "duckduckgo.com", "html.duckduckgo.com",
         "en.wikipedia.org")

def classify(value):
    text = str(value).lower()
    for tokens, label in (
        (("captcha", "challenge"), "captcha"),
        (("suspend",), "suspended"),
        (("429", "rate limit", "too many requests"), "rate_limited"),
        (("403", "forbidden", "access denied"), "forbidden"),
        (("timeout", "timed out"), "timeout"),
        (("certificate", "ssl", "tls"), "tls"),
        (("connection", "network", "resolve"), "network"),
        (("no results",), "no_results"),
    ):
        if any(t in text for t in tokens):
            return label
    return "other"

def valid_link(url):
    try:
        p = urlsplit(url)
        return p.scheme in ("https", "http") and bool(p.hostname)
    except (ValueError, TypeError):
        return False

def provenance(row):
    e, es = row.get("engine"), row.get("engines")
    names = {e} if isinstance(e, str) else set()
    if isinstance(es, list):
        names.update(x for x in es if isinstance(x, str))
    return names

def native_probe():
    _, _, body = base.smoke.request("/config", timeout=10)
    inventory = {e["name"]: e for e in json.loads(body)["engines"]}
    rows = []
    for name in NATIVE:
        if name not in inventory:
            rows.append({"engine": name, "status": "not_loaded"})
            continue
        start = time.monotonic()
        try:
            _, _, body = base.smoke.request("/search", {
                "q": QUERIES[0], "format": "json", "language": "en",
                "engines": name}, timeout=15)
            obj = json.loads(body)
            results = [r for r in obj.get("results", []) if isinstance(r, dict)
                       and name in provenance(r) and valid_link(r.get("url")) and r.get("title")]
            boxes = [r for r in obj.get("infoboxes", []) if isinstance(r, dict)
                     and name in provenance(r) and r.get("content")]
            errors = [classify(x[1]) for x in obj.get("unresponsive_engines", [])
                      if isinstance(x, list) and len(x) > 1 and x[0] == name]
            rows.append({"engine": name, "enabled": inventory[name].get("enabled"),
                         "results": len(results), "infoboxes": len(boxes),
                         "error_classes": errors,
                         "status": "ok" if (results or boxes) and not errors else "failed",
                         "elapsed_ms": round((time.monotonic() - start) * 1000)})
        except Exception as exc:
            rows.append({"engine": name, "status": "error",
                         "error_class": classify(exc)})
    return rows

# Run the same simple TLS/DNS reachability probe on guest and in the current
# container. No search query, cookie, credential, address, or body in output.
NETWORK_PROBE = r'''
import json,socket,urllib.request,urllib.error,ssl
hosts=("www.google.com","duckduckgo.com","html.duckduckgo.com","en.wikipedia.org")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
out={}
for host in hosts:
    row={}
    try:
        fam={x[0] for x in socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)}
        row["ipv4_dns"]=socket.AF_INET in fam
        row["ipv6_dns"]=socket.AF_INET6 in fam
    except OSError:
        row["dns_error"]=True
    try:
        req=urllib.request.Request("https://"+host+"/",method="GET",
            headers={"User-Agent":"TethysSearch-diagnostics/0.1"})
        with opener.open(req,timeout=8) as response:
            row["http_status"]=response.status
    except urllib.error.HTTPError as e:
        row["http_status"]=e.code
    except Exception as e:
        row["error_type"]=type(e).__name__
    out[host]=row
print(json.dumps(out,sort_keys=True))
'''

def strict_selection(original, expected, backend, observed):
    def select(category, requested):
        if category != "text" or requested != backend:
            raise RuntimeError("unexpected backend selection")
        engines = original(category, requested)
        if len(engines) != 1 or type(engines[0]) is not expected:
            raise RuntimeError("unexpected fallback or multiple engines")
        observed.append(type(engines[0]).__name__)
        return engines
    return select

def child():
    # The exact wheel is pinned. Fail if the private selection API changes.
    from ddgs import DDGS
    from ddgs.engines import ENGINES
    if importlib.metadata.version("ddgs") != DDGS_VERSION:
        raise RuntimeError("unexpected ddgs version")
    logging.disable(logging.CRITICAL)
    backend = sys.argv[2]
    if backend not in BACKENDS:
        raise ValueError("unexpected backend")
    expected = ENGINES["text"].get(backend)
    if expected is None:
        print(json.dumps({"backend": backend, "status": "not_supported"}))
        return 0
    d = DDGS(timeout=8, verify=True)
    original = d._get_engines
    observed = []
    d._get_engines = strict_selection(original, expected, backend, observed)
    rows = []
    for index, query in enumerate(QUERIES):
        start = time.monotonic()
        before = len(observed)
        try:
            results = d.text(query, backend=backend, region="us-en", max_results=10)
            if len(observed) != before + 1:
                raise RuntimeError("engine selection not observed")
            valid = [r for r in results if isinstance(r, dict) and
                     isinstance(r.get("title"), str) and r["title"] and valid_link(r.get("href"))]
            row = {"query_id": index, "results": len(valid),
                   "status": "ok" if valid else "no_results"}
        except Exception as exc:
            row = {"query_id": index, "status": "error",
                   "error_class": classify(exc), "exception_type": type(exc).__name__}
        row["elapsed_ms"] = round((time.monotonic()-start)*1000)
        rows.append(row)
        if row["status"] != "ok":
            break
    print(json.dumps({"backend": backend, "status": "ok" if len(rows) == len(QUERIES)
                      and all(r["status"] == "ok" for r in rows) else "failed",
                      "selected_class": observed[-1] if observed else None, "queries": rows},
                     sort_keys=True))
    return 0

def process(args, timeout, *, input=None):
    p = subprocess.run(args, text=True, input=input, capture_output=True, timeout=timeout)
    if p.returncode:
        raise base.GateError(f"{Path(args[0]).name} exit {p.returncode}")
    return p.stdout

def install_and_test(container_pid):
    # No package installation as root, no persistent service or broad sudo.
    # python3-venv is a Debian runtime prerequisite if not already present.
    account = pwd.getpwnam("nobody")
    if account.pw_uid == 0:
        raise base.GateError("invalid probe account")
    with tempfile.TemporaryDirectory(prefix="tethys-provider-probe-") as raw:
        tmp = Path(raw)
        os.chown(tmp, account.pw_uid, account.pw_gid)
        os.chmod(tmp, 0o700)
        venv = tmp / "venv"
        prefix = ["runuser", "-u", account.pw_name, "--", "env", "-i",
                  "PATH=/usr/bin:/bin", "HOME="+raw, "LANG=C.UTF-8",
                  "PIP_CONFIG_FILE=/dev/null", "PIP_NO_CACHE_DIR=1",
                  "PIP_DISABLE_PIP_VERSION_CHECK=1", "PYTHONDONTWRITEBYTECODE=1"]
        process(prefix + ["/usr/bin/python3", "-m", "venv", str(venv)], 60)
        py = str(venv / "bin/python")
        pip = prefix + [py, "-m", "pip", "--isolated"]
        process(pip + ["download", "--index-url", "https://pypi.org/simple",
                       "--only-binary=:all:", "--no-deps", "--dest", raw,
                       "ddgs=="+DDGS_VERSION], 120)
        wheel = tmp / ("ddgs-"+DDGS_VERSION+"-py3-none-any.whl")
        # Verify as unprivileged user before installing. The entire directory is
        # temporary and never treated as trusted root code.
        check = "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())"
        digest = process(prefix + [py, "-c", check, str(wheel)], 15).strip()
        base.require(digest == DDGS_WHEEL_SHA256, "DDGS wheel digest mismatch")
        process(pip + ["install", "--index-url", "https://pypi.org/simple",
                       "--only-binary=:all:", str(wheel)], 180)
        process(pip + ["check"], 30)
        versions = json.loads(process(pip + ["list", "--format=json"], 30))
        probes = []
        for backend in BACKENDS:
            command = prefix + [py, str(Path(__file__).resolve()), "ddgs-child", backend]
            try:
                guest = json.loads(process(command, 45))
            except (base.GateError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
                guest = {"backend": backend, "status": "error",
                         "error_type": type(exc).__name__}
            entry = {"backend": backend, "guest": guest}
            # Only compare the same working client on the same standard Docker
            # network; never repeat a rejected backend via another network.
            if guest.get("status") == "ok":
                try:
                    entry["container_netns"] = json.loads(process(
                        ["nsenter", "--net=/proc/"+str(container_pid)+"/ns/net", "--"] + command, 45))
                except (base.GateError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
                    entry["container_netns"] = {"status": "error", "error_type": type(exc).__name__}
            else:
                entry["container_netns"] = {"status": "not_tested_after_failure"}
            probes.append(entry)
        return {"version": DDGS_VERSION, "wheel_sha256_verified": True,
                "dependencies": [{"name": x["name"], "version": x["version"]} for x in versions],
                "probes": probes}

def apply():
    base.require(os.geteuid() == 0, "operator sudo required")
    base.RECEIPT = RECEIPT
    revision = base.check_target()
    report = {"checkpoint": "C002P", "revision": revision, "status": "in_progress"}
    base.save_receipt(report)
    stage = "preflight"
    try:
        base.run(["/usr/bin/python3", "-m", "unittest", "discover", "-s",
                  str(base.ROOT / "tests"), "-p", "test_*.py"], timeout=45)
        report["offline_tests"] = "passed"
        base.smoke.ready()
        cid = base.inspect_core()
        settings_hash = base.fingerprint()
        stage = "native"
        report["native"] = native_probe()
        base.save_receipt(report)
        stage = "network"
        report["guest_network"] = json.loads(process(
            ["/usr/bin/python3", "-c", NETWORK_PROBE], 55))
        container_py = process(["docker", "exec", cid, "sh", "-c",
            "command -v python3 || command -v python || test ! -x /usr/local/searxng/.venv/bin/python || echo /usr/local/searxng/.venv/bin/python"], 10).strip()
        base.require(bool(re.fullmatch(r"/[A-Za-z0-9_./-]+", container_py)), "container python not found")
        report["container_network"] = json.loads(process(
            ["docker", "exec", cid, container_py, "-c", NETWORK_PROBE], 55))
        base.save_receipt(report)
        stage = "venv_prerequisite"
        p = subprocess.run(["dpkg-query", "-W", "-f=${Status}", "python3-venv"],
                           text=True, capture_output=True)
        if p.returncode or p.stdout.strip() != "install ok installed":
            process(["apt-get", "update"], 180)
            process(["apt-get", "-y", "--no-install-recommends", "install", "python3-venv"], 240)
            report["installed_venv_prerequisite"] = True
        stage = "ddgs"
        pid = int(process(["docker", "inspect", "--format", "{{.State.Pid}}", cid], 15).strip())
        base.require(pid > 1, "invalid container network namespace")
        report["ddgs"] = install_and_test(pid)
        base.require(base.fingerprint() == settings_hash, "live configuration changed")
        base.require(base.inspect_core() == cid, "live container changed")
        report["status"] = "diagnosed"
        report["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0
    except (base.GateError, OSError, ValueError, KeyError, TypeError,
            RuntimeError, subprocess.TimeoutExpired) as exc:
        report.update(status="failed", failed_stage=stage, error_type=type(exc).__name__)
        if isinstance(exc, base.GateError):
            report["reason"] = str(exc)
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 1

def verify():
    revision = base.check_target()
    st = RECEIPT.lstat()
    base.require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022
                 and st.st_size <= 16384, "invalid receipt")
    report = json.loads(RECEIPT.read_text())
    base.require(report.get("revision") == revision and report.get("checkpoint") == "C002P",
                 "receipt revision differs")
    print(json.dumps(report, sort_keys=True), flush=True)
    base.smoke.ready()
    base.nonloopback_closed()
    return 0 if report.get("status") == "diagnosed" else 1

def main():
    if len(sys.argv) == 3 and sys.argv[1] == "ddgs-child":
        return child()
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("apply", "verify"))
    args = parser.parse_args()
    try:
        return apply() if args.action == "apply" else verify()
    except (base.GateError, OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.TimeoutExpired) as exc:
        print("C002P_FAILED", type(exc).__name__, flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())

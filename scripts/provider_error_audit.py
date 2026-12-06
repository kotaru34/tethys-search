#!/usr/bin/env python3
"""Read-only provider failure audit of the accepted Wikimedia deployment."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

import c002 as base
import search_quality as quality

RECEIPT = Path("/var/lib/tethys-search/acceptance/C002A.json")
WD_RECEIPT = Path("/var/lib/tethys-search/acceptance/C002WD.json")
WD_REV = "9ca45d014a099361c8c2a3a23e2713180a2e38d1"
PROVIDERS = ("google", "duckduckgo", "duckduckgo web")
ENGINE_LOG = re.compile(r"\bsearx\.(?:engines|network)\.(duckduckgo web|duckduckgo_web|duckduckgo|google)(?=\s|:|$)", re.I)
HTTP_STATUS = re.compile(r"(?:HTTP(?:/[123](?:\.\d)?)?\s*(?:error\s*)?\[?|status(?:_code)?\s*[:=]\s*)([1-5]\d\d)\b", re.I)
STAGES = {
    "detect_google_sorry": "google_challenge_detection",
    "_fetch_first_page_link": "ddg_web_bootstrap",
    "_send_http_request": "http_transport",
    "raise_for_httperror": "http_status_check",
    "request": "request_preparation",
    "response": "response_parser",
    "search_multiple_requests": "search_deadline",
}
MARKERS = {
    "captcha": ("captcha", "challenge-form", "challenge form"),
    "access_denied": ("accessdenied", "access denied", "forbidden"),
    "rate_limited": ("toomanyrequests", "rate limit", "too many requests"),
    "missing_first_page_link": ("failed to load first page js url",),
    "missing_pagination_token": ("vqd missed",),
    "google_sorry": ("/sorry/", "sorry.google.com"),
    "timeout": ("timeout", "timed out"),
    "parser_error": ("xpath", "jsondecodeerror", "keyerror"),
    "tls_error": ("certificate", "sslerror", "tlserror"),
    "suspended": ("suspended",),
}

def classify(text):
    lower = text.lower()
    return sorted(name for name, needles in MARKERS.items() if any(n in lower for n in needles))

def status_codes(text):
    return sorted({int(m.group(1)) for m in HTTP_STATUS.finditer(text)})

def summarize_metrics(obj):
    base.require(isinstance(obj, dict), "invalid engine error metrics")
    out = {}
    for provider in PROVIDERS:
        records = obj.get(provider, [])
        base.require(isinstance(records, list), "invalid per-engine metrics")
        unique = set()
        for row in records[:100]:
            if not isinstance(row, dict):
                continue
            # Inspect locally; never return raw error parameters, code or messages.
            content = " ".join(str(row.get(k, "")) for k in (
                "exception_classname", "log_message", "log_parameters"))
            stage = STAGES.get(row.get("function"), "other")
            unique.add((stage, tuple(classify(content)), tuple(status_codes(content))))
        out[provider] = {"contexts": len(records), "observations": [
            {"stage": s, "classes": list(c), "http_statuses": list(h)}
            for s, c, h in sorted(unique)[:30]]}
    return out

def summarize_logs(raw):
    out = {n: {"matched_lines": 0, "classes": {}, "http_statuses": {}} for n in PROVIDERS}
    for line in raw.splitlines():
        match = ENGINE_LOG.search(line)
        if not match:
            continue
        provider = match.group(1).lower().replace("_", " ")
        row = out[provider]
        row["matched_lines"] += 1
        for label in classify(line):
            row["classes"][label] = row["classes"].get(label, 0) + 1
        for code in status_codes(line):
            key = str(code)
            row["http_statuses"][key] = row["http_statuses"].get(key, 0) + 1
    return out

def main():
    base.require(os.geteuid() == 0, "operator sudo required for existing Docker logs")
    base.RECEIPT = RECEIPT
    revision = base.check_target()
    report = {"checkpoint": "C002A", "revision": revision, "status": "in_progress",
              "new_upstream_searches": 0}
    base.save_receipt(report)
    stage = "preflight"
    try:
        p = subprocess.run(["/usr/bin/python3", str(base.ROOT/"scripts/offline_check.py")],
                           capture_output=True, text=True, timeout=45)
        report["offline_test_summary"] = json.loads(p.stdout)
        base.require(p.returncode == 0 and report["offline_test_summary"]["status"] == "passed",
                     "offline tests failed")
        st = WD_RECEIPT.lstat()
        base.require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022
                     and st.st_size <= 16384, "invalid previous Wikimedia receipt")
        wd = json.loads(WD_RECEIPT.read_text())
        base.require(wd.get("status") == "passed" and wd.get("revision") == WD_REV
                     and wd.get("image") == base.image_ref(), "previous Wikimedia receipt differs")
        digest = hashlib.sha256(quality.SETTINGS.read_bytes()).hexdigest()
        base.require(digest == wd.get("settings_sha256"), "working Wikimedia settings changed")
        base.smoke.ready()
        cid = base.inspect_core()
        original = base.fingerprint()
        report["working_wikimedia_settings_verified"] = True
        stage = "local_metrics"
        cfg = quality.get_json("/config")
        report["inventory"] = [{"name": e["name"], "enabled": e.get("enabled")}
                               for e in cfg["engines"] if isinstance(e, dict)
                               and e.get("name") in PROVIDERS + ("wikipedia", "wikidata")]
        report["metrics"] = summarize_metrics(quality.get_json("/stats/errors"))
        base.save_receipt(report)
        stage = "local_logs"
        p = subprocess.run(["docker", "logs", "--tail", "1500", cid], text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        base.require(p.returncode == 0, "Docker log read failed")
        report["logs"] = summarize_logs(p.stdout)
        stage = "unchanged"
        base.require(base.fingerprint() == original and base.inspect_core() == cid,
                     "core configuration or identity changed")
        report["status"] = "audited"
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0
    except quality.EXCEPTIONS as exc:
        report.update(status="failed", failed_stage=stage, error_type=type(exc).__name__)
        if isinstance(exc, base.GateError):
            report["reason"] = str(exc)
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 1

if __name__ == "__main__":
    try:
        sys.exit(main())
    except quality.EXCEPTIONS as exc:
        print("C002A_FAILED", type(exc).__name__, flush=True)
        sys.exit(1)

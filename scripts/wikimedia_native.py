#!/usr/bin/env python3
"""C002W2: native Wikimedia setup correction, bounded diagnosis and rollback."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import c002 as base
import search_quality as quality

RECEIPT = Path("/var/lib/tethys-search/acceptance/C002W2.json")
CANDIDATE = base.DEPLOY / "settings.wikimedia-native.yml.example"
EXCEPTIONS = quality.EXCEPTIONS
LOG_MARKERS = {
    "missing_wikipedia_contact": "wikipedia engine requires general.contact_url",
    "missing_wikidata_contact": "wikidata engine requires general.contact_url",
    "ambiguous_name": "ambiguous name",
    "ambiguous_shortcut": "ambiguous shortcut",
    "missing_engine_attribute": "missing engine config attribute",
    "engine_registration_failed": "can't register engine",
    "settings_error": "searxsettingsexception",
    "yaml_error": "yamlerror",
    "permission_denied": "permission denied",
    "traceback": "traceback (most recent call last)",
    "access_denied": "searxengineaccessdenied",
    "captcha": "searxenginecaptcha",
    "http_403": "http error [403]",
    "http_429": "http error [429]",
}

def classify_logs(raw):
    lower = raw.lower()
    return {name: lower.count(marker) for name, marker in LOG_MARKERS.items()
            if marker in lower}

def diagnostic_logs(since):
    # Never print raw logs: they may contain the query, headers or configuration.
    try:
        ids = base.compose("ps", "-aq", "core").splitlines()
        if len(ids) != 1:
            return {"status": "container_not_unique"}
        p = subprocess.run(["docker", "logs", "--since", str(since), "--tail", "200", ids[0]],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, timeout=30)
        return {"status": "ok" if p.returncode == 0 else "unavailable",
                "classes": classify_logs(p.stdout)}
    except EXCEPTIONS as exc:
        return {"status": "unavailable", "error_type": type(exc).__name__}

def inventory_gate():
    cfg = quality.get_json("/config")
    rows = cfg.get("engines")
    base.require(isinstance(rows, list), "engine inventory unavailable")
    names = {r.get("name"): r for r in rows if isinstance(r, dict)}
    base.require("wikipedia" in names and names["wikipedia"].get("enabled") is True,
                 "native Wikipedia missing or disabled")
    return {"wikipedia_loaded": True, "wikidata_loaded": "wikidata" in names}

def error_class(value):
    text = str(value).lower()
    for words, label in (
        (("timeout", "timed out"), "timeout"),
        (("captcha", "challenge"), "captcha"),
        (("403", "forbidden", "access denied"), "forbidden"),
        (("429", "too many requests", "rate limit"), "rate_limited"),
        (("suspend",), "suspended"),
        (("certificate", "ssl", "tls"), "tls"),
        (("connection", "network", "resolve"), "network"),
        (("http",), "http_error"),
    ):
        if any(word in text for word in words):
            return label
    return "other"

def wiki_probe(engine, query, lang):
    start = time.monotonic()
    obj = quality.get_json("/search", {"q": query, "format": "json",
                          "language": lang, "engines": engine})
    rows = obj.get("results", [])
    boxes = obj.get("infoboxes", [])
    errors = obj.get("unresponsive_engines", [])
    base.require(isinstance(rows, list) and isinstance(boxes, list) and isinstance(errors, list),
                 "invalid query response schema")
    domain = "wikipedia.org" if engine == "wikipedia" else "wikidata.org"
    def matches(url):
        return isinstance(url, str) and quality.host_matches(url, domain)
    valid = [r for r in rows if isinstance(r, dict) and engine in quality.provenance(r)
             and isinstance(r.get("title"), str) and r["title"] and matches(r.get("url"))]
    valid_boxes = [b for b in boxes if isinstance(b, dict) and engine in quality.provenance(b)
                   and isinstance(b.get("urls"), list)
                   and any(isinstance(u, dict) and matches(u.get("url")) for u in b["urls"])]
    # Explicit engine and categories are additive in pinned upstream webadapter.
    # Reject foreign provenance/errors instead of mistaking them for engine failure.
    foreign_errors = sum(not isinstance(e, (list, tuple)) or not e or e[0] != engine
                         for e in errors)
    foreign_results = sum(isinstance(r, dict) and bool(quality.provenance(r) - {engine})
                          for r in rows + boxes)
    ok = bool(valid if engine == "wikipedia" else valid or valid_boxes) and not errors and not foreign_results
    return {"engine": engine, "language": lang, "results": len(valid),
            "infoboxes": len(valid_boxes), "unresponsive": len(errors),
            "foreign_errors": foreign_errors, "foreign_results": foreign_results,
            "error_classes": [error_class(e[1]) for e in errors
                              if isinstance(e, (list, tuple)) and len(e) > 1 and e[0] == engine],
            "elapsed_ms": round((time.monotonic()-start)*1000), "status": "ok" if ok else "failed"}

def wiki_gate(report=None):
    for query, lang in (("FreeBSD", "en"), ("Linux", "de")):
        row = wiki_probe("wikipedia", query, lang)
        if report is not None:
            report.setdefault("queries", []).append(row)
            base.save_receipt(report)
        print(json.dumps(row, sort_keys=True), flush=True)
        base.require(not row["foreign_errors"] and not row["foreign_results"],
                     "individual Wikipedia query not isolated: " + lang)
        base.require(row["status"] == "ok", "native Wikipedia query failed: " + lang)

def apply():
    base.RECEIPT = RECEIPT
    base.require(os.geteuid() == 0, "operator sudo required")
    report = {"checkpoint": "C002W2", "revision": base.check_target(),
              "image": base.image_ref(), "status": "in_progress", "google_ddg_accepted": False}
    base.save_receipt(report)
    stage, changed, since = "offline_tests", False, int(time.time())
    settings = quality.SETTINGS
    try:
        result = subprocess.run(["/usr/bin/python3", str(base.ROOT / "scripts/offline_check.py")],
                                text=True, capture_output=True, timeout=45)
        report["offline_test_summary"] = json.loads(result.stdout)
        base.save_receipt(report)
        base.require(result.returncode == 0 and
                     report["offline_test_summary"]["status"] == "passed",
                     "offline regression tests failed; see offline_test_summary")
        report["offline_tests"] = "passed"
        stage = "preflight"
        base.smoke.ready()
        base.inspect_core()
        for path in (base.STATE, settings.parent):
            base.require(stat.S_ISDIR(path.lstat().st_mode), "unsafe settings directory")
        st = settings.lstat()
        base.require(stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022, "unsafe settings file")
        old, new = settings.read_bytes(), CANDIDATE.read_bytes()
        base.require(old in (quality.BASELINE.read_bytes(), new),
                     "unknown live settings; refusing overwrite")
        secret_hash = base.fingerprint()[0]
        report["baseline_logs"] = diagnostic_logs(0)
        base.save_receipt(report)
        stage = "migration"
        if old != new:
            changed = True
            quality.replace_settings(new, st)
            base.compose("restart", "core", timeout=120)
        stage = "readiness"
        base.smoke.ready()
        base.inspect_core()
        stage = "engine_inventory"
        report.update(inventory_gate())
        base.save_receipt(report)
        stage = "wikipedia_queries"
        wiki_gate(report)
        stage = "baseline_search"
        base.require(base.smoke.search(), "general search failed")
        stage = "persistence"
        base.require(settings.read_bytes() == new and base.fingerprint()[0] == secret_hash,
                     "settings or secret changed")
        report["settings_sha256"] = hashlib.sha256(new).hexdigest()
        report["wikipedia"] = "passed"
        # Wikidata's upstream service may have separate restrictions. Its failure
        # must not erase a verified Wikipedia repair, nor be marked as passed.
        stage = "wikidata"
        if report["wikidata_loaded"]:
            try:
                report["wikidata"] = wiki_probe("wikidata", "FreeBSD", "en")
            except EXCEPTIONS as exc:
                report["wikidata"] = {"status": "error", "error_type": type(exc).__name__}
        else:
            report["wikidata"] = {"status": "not_loaded"}
        report["candidate_logs"] = diagnostic_logs(since)
        report["status"] = "wikipedia_passed"
        report["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0
    except EXCEPTIONS as exc:
        report.update(status="failed", failed_stage=stage, error_type=type(exc).__name__,
                      candidate_logs=diagnostic_logs(since))
        if isinstance(exc, base.GateError):
            report["reason"] = str(exc)
        elif stage == "readiness":
            report["reason"] = "candidate HTML readiness did not pass"
        if changed:
            try:
                quality.replace_settings(old, st)
                base.compose("restart", "core", timeout=120)
                base.smoke.ready()
                base.inspect_core()
                base.require(settings.read_bytes() == old and base.fingerprint()[0] == secret_hash,
                             "rollback configuration mismatch")
                report["rollback"] = "restored"
            except EXCEPTIONS as rollback_exc:
                report["rollback"] = "failed_operator_review_required"
                report["rollback_error_type"] = type(rollback_exc).__name__
        else:
            report["rollback"] = "not_modified"
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 1

def verify():
    revision = base.check_target()
    st = RECEIPT.lstat()
    base.require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022
                 and st.st_size <= 16384, "invalid receipt")
    report = json.loads(RECEIPT.read_text())
    base.require(report.get("revision") == revision and report.get("checkpoint") == "C002W2"
                 and report.get("image") == base.image_ref(), "receipt metadata differs")
    print(json.dumps(report, sort_keys=True), flush=True)
    base.require(report.get("status") == "wikipedia_passed", "operator migration failed")
    base.require(report.get("settings_sha256") == hashlib.sha256(CANDIDATE.read_bytes()).hexdigest(),
                 "settings digest mismatch")
    base.smoke.ready()
    base.nonloopback_closed()
    inventory_gate()
    wiki_gate()
    print("C002W2_WIKIPEDIA_INDEPENDENT_OK", flush=True)
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("apply", "verify"))
    args = parser.parse_args()
    try:
        return apply() if args.action == "apply" else verify()
    except EXCEPTIONS as exc:
        print("C002W2_FAILED", type(exc).__name__, flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())

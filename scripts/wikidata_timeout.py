#!/usr/bin/env python3
"""C002WD: bounded Wikidata timeout trial on the working Wikimedia baseline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import wikimedia_native as w

base, quality = w.base, w.quality
RECEIPT = Path("/var/lib/tethys-search/acceptance/C002WD.json")
CANDIDATE = base.DEPLOY / "settings.wikidata.yml.example"

def timeout_gate(row):
    base.require(not row["foreign_errors"] and not row["foreign_results"],
                 "Wikidata query not isolated")
    base.require(row["status"] == "ok", "Wikidata did not return sourced results")
    base.require(row["elapsed_ms"] < 8500, "Wikidata exceeded bounded latency")

def apply():
    base.RECEIPT = RECEIPT
    base.require(os.geteuid() == 0, "operator sudo required")
    report = {"checkpoint": "C002WD", "revision": base.check_target(),
              "image": base.image_ref(), "status": "in_progress", "google_ddg_accepted": False}
    base.save_receipt(report)
    stage, changed, since = "offline_tests", False, int(time.time())
    settings = quality.SETTINGS
    try:
        p = subprocess.run(["/usr/bin/python3", str(base.ROOT/"scripts/offline_check.py")],
                           capture_output=True, text=True, timeout=45)
        report["offline_test_summary"] = json.loads(p.stdout)
        base.require(p.returncode == 0 and report["offline_test_summary"]["status"] == "passed",
                     "offline tests failed")
        stage = "preflight"
        base.smoke.ready()
        base.inspect_core()
        w.inventory_gate()
        for path in (base.STATE, settings.parent):
            base.require(stat.S_ISDIR(path.lstat().st_mode), "unsafe settings directory")
        st = settings.lstat()
        base.require(stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022, "unsafe settings file")
        old, new = settings.read_bytes(), CANDIDATE.read_bytes()
        base.require(old in (w.CANDIDATE.read_bytes(), new),
                     "live settings do not match working Wikimedia baseline")
        secret_hash = base.fingerprint()[0]
        stage = "migration"
        if old != new:
            changed = True
            quality.replace_settings(new, st)
            base.compose("restart", "core", timeout=120)
        stage = "readiness"
        base.smoke.ready()
        base.inspect_core()
        report.update(w.inventory_gate())
        base.require(report["wikidata_loaded"], "Wikidata not loaded")
        stage = "wikidata_query"
        row = w.wiki_probe("wikidata", "FreeBSD", "en")
        report["wikidata"] = row
        base.save_receipt(report)
        print(json.dumps(row, sort_keys=True), flush=True)
        timeout_gate(row)
        stage = "wikipedia_regression"
        w.wiki_gate(report)
        stage = "persistence"
        base.require(settings.read_bytes() == new and base.fingerprint()[0] == secret_hash,
                     "settings or secret changed")
        report["settings_sha256"] = hashlib.sha256(new).hexdigest()
        report["status"] = "passed"
        report["candidate_logs"] = w.diagnostic_logs(since)
        report["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 0
    except w.EXCEPTIONS as exc:
        report.update(status="failed", failed_stage=stage, error_type=type(exc).__name__,
                      candidate_logs=w.diagnostic_logs(since))
        if isinstance(exc, base.GateError):
            report["reason"] = str(exc)
        if changed:
            try:
                quality.replace_settings(old, st)
                base.compose("restart", "core", timeout=120)
                base.smoke.ready()
                base.inspect_core()
                w.inventory_gate()
                base.require(settings.read_bytes() == old and base.fingerprint()[0] == secret_hash,
                             "rollback configuration mismatch")
                w.wiki_gate()
                report["rollback"] = "working_wikipedia_restored"
            except w.EXCEPTIONS as rollback_exc:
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
    base.require(report.get("revision") == revision and report.get("checkpoint") == "C002WD"
                 and report.get("image") == base.image_ref(), "receipt metadata differs")
    print(json.dumps(report, sort_keys=True), flush=True)
    base.smoke.ready()
    base.nonloopback_closed()
    w.inventory_gate()
    w.wiki_gate()
    if report.get("status") != "passed":
        return 1
    base.require(report.get("settings_sha256") == hashlib.sha256(CANDIDATE.read_bytes()).hexdigest(),
                 "settings digest mismatch")
    timeout_gate(w.wiki_probe("wikidata", "FreeBSD", "en"))
    print("C002WD_INDEPENDENT_OK", flush=True)
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("apply", "verify"))
    args = parser.parse_args()
    try:
        return apply() if args.action == "apply" else verify()
    except w.EXCEPTIONS as exc:
        print("C002WD_FAILED", type(exc).__name__, flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())

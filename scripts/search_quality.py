#!/usr/bin/env python3
"""C002Q: operator-only config migration; read-only evidence and search checks."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit

import c002 as base

RECEIPT = Path("/var/lib/tethys-search/acceptance/C002Q.json")
SETTINGS = base.STATE / "core-config/settings.yml"
BASELINE = base.DEPLOY / "settings.yml.example"
CANDIDATE = base.DEPLOY / "settings.quality.yml.example"
ENGINES = ("bing", "brave", "yahoo", "mwmbl", "wikipedia")
PRIMARY = {"bing", "brave", "mwmbl"}
# Independence is a fact about the source, not a name. Yahoo answers are served from the Bing
# index, so a Bing row plus a Yahoo row is one source counted twice. Each engine maps to the
# group it actually belongs to; two engines count as independent only across different groups.
INDEPENDENCE_GROUP = {"bing": "bing", "yahoo": "bing", "mwmbl": "mwmbl", "brave": "brave",
                      "duckduckgo": "duckduckgo", "wikipedia": "wikipedia", "wikidata": "wikidata",
                      "google cse": "google"}
# A second engine from the same group is counted once, so no row can satisfy the gate by
# agreeing with itself.


BLOCKED = {"google", "duckduckgo", "google cse", "qwant", "yep"}
EXCEPTIONS = (base.GateError, OSError, ValueError, KeyError, TypeError,
              RuntimeError, subprocess.TimeoutExpired)
require = base.require


def distinct_groups(names):
    # An engine not in the table is counted as its own group, never as a proxy for another.
    return sorted({INDEPENDENCE_GROUP.get(name, name) for name in names if name})

def host_matches(url, domain):
    try:
        p = urlsplit(url)
        h = (p.hostname or "").rstrip(".").lower()
        return p.scheme in ("http", "https") and bool(h) and (
            h == domain or h.endswith("." + domain))
    except (ValueError, TypeError):
        return False

def provenance(row):
    e = row.get("engine")
    es = row.get("engines")
    names = {e} if isinstance(e, str) else set()
    if isinstance(es, list):
        names.update(x for x in es if isinstance(x, str))
    return names

def analyze(obj, engine=None, domain=None):
    require(isinstance(obj, dict), "invalid JSON response")
    rows = obj.get("results")
    errors = obj.get("unresponsive_engines")
    require(isinstance(rows, list) and isinstance(errors, list), "invalid result schema")
    valid = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = row.get("url")
        if not isinstance(url, str) or not isinstance(row.get("title"), str) or not row["title"]:
            continue
        try:
            p = urlsplit(url)
            if p.scheme not in ("http", "https") or not p.hostname:
                continue
        except ValueError:
            continue
        names = provenance(row)
        if engine is not None and engine not in names:
            continue
        if engine is None and not names.intersection(ENGINES):
            continue
        if engine == "wikipedia" and not host_matches(url, "wikipedia.org"):
            continue
        valid.append((url, names))
    providers = set().union(*(names for _, names in valid))
    return {"results": len(valid), "providers": sorted(providers.intersection(ENGINES)),
            "unresponsive": len(errors),
            "expected_domain": any(host_matches(url, domain) for url, _ in valid) if domain else None}

def get_json(path, fields=None):
    status, kind, body = base.smoke.request(path, fields, timeout=20)
    require(status == 200 and kind == "application/json", "unexpected HTTP response")
    return json.loads(body)

def config_gate():
    cfg = get_json("/config")
    rows = cfg.get("engines")
    require(isinstance(rows, list), "engine inventory missing")
    enabled = {e["name"] for e in rows if isinstance(e, dict)
               and e.get("enabled") is True and "general" in e.get("categories", [])}
    require(enabled == set(ENGINES), "effective general defaults differ")
    return sorted(enabled)

def query(query_id, q, language="en", engine=None, domain=None):
    fields = {"q": q, "format": "json", "language": language}
    if engine:
        fields["engines"] = engine
    else:
        fields["categories"] = "general"
    start = time.monotonic()
    row = analyze(get_json("/search", fields), engine, domain)
    row.update(test=query_id, engine=engine, elapsed_ms=round((time.monotonic()-start)*1000))
    print(json.dumps(row, sort_keys=True), flush=True)
    return row

def individual_gate(row):
    require(row["results"] > 0 and row["unresponsive"] == 0,
            "individual provider probe failed: " + row["engine"])

def general_gate(row):
    groups = distinct_groups(row["providers"])
    require(row["results"] >= 5 and len(PRIMARY.intersection(groups)) >= 2,
            "insufficient independent general-search sources")
    require(row["unresponsive"] == 0, "general query reported upstream errors")
    if row["expected_domain"] is not None:
        require(row["expected_domain"], "known official source missing")

def replace_settings(data, owner):
    fd, tmp = tempfile.mkstemp(prefix=".settings-quality-", dir=SETTINGS.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            os.fchown(f.fileno(), owner.st_uid, owner.st_gid)
            os.fchmod(f.fileno(), stat.S_IMODE(owner.st_mode))
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, SETTINGS)
        dfd = os.open(SETTINGS.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def apply():
    base.RECEIPT = RECEIPT
    require(os.geteuid() == 0, "operator sudo required")
    revision = base.check_target()
    report = {"checkpoint": "C002Q", "revision": revision, "image": base.image_ref(),
              "status": "in_progress", "queries": [], "checks": {}}
    base.save_receipt(report)
    stage = "preflight"
    old = None
    changed = False
    def mark(label):
        report["checks"][label] = True
        base.save_receipt(report)
        print("PASS", label, flush=True)
    def record(row):
        report["queries"].append(row)
        base.save_receipt(report)
        return row
    try:
        base.run(["python3", "-m", "unittest", "discover", "-s", str(base.ROOT/"tests"),
                  "-p", "test_*.py"], timeout=45)
        base.smoke.ready()
        base.inspect_core()
        for p in (base.STATE, SETTINGS.parent):
            require(stat.S_ISDIR(p.lstat().st_mode), "configuration directory is not a real directory")
        st = SETTINGS.lstat()
        require(stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022, "unsafe settings file")
        old = SETTINGS.read_bytes()
        new = CANDIDATE.read_bytes()
        require(old in (BASELINE.read_bytes(), new), "unknown live settings; refusing overwrite")
        secret_hash = base.fingerprint()[0]
        mark("preflight_offline_tests")
        stage = "migration"
        if old != new:
            changed = True
            replace_settings(new, st)
            base.compose("restart", "core", timeout=120)
        base.smoke.ready()
        cid = base.inspect_core()
        require(SETTINGS.read_bytes() == new, "runtime settings differ")
        require(base.fingerprint()[0] == secret_hash, "secret changed")
        report["enabled_general"] = config_gate()
        mark("settings_and_ports")
        stage = "individual"
        for e in ENGINES:
            row = record(query("individual", "FreeBSD", engine=e))
            individual_gate(row)
        mark("all_configured_providers")
        stage = "general"
        for ident, q, lang, domain in (
            ("freebsd", "FreeBSD documentation", "en", "freebsd.org"),
            ("debian", "Debian security updates", "en", "debian.org"),
            ("german", "Linux Paketverwaltung", "de", None),
        ):
            general_gate(record(query(ident, q, lang, domain=domain)))
        mark("general_quality")
        stage = "restart"
        base.compose("restart", "core", timeout=120)
        base.smoke.ready()
        cid = base.inspect_core()
        require(config_gate() == sorted(ENGINES), "configuration drift after restart")
        require(SETTINGS.read_bytes() == new and base.fingerprint()[0] == secret_hash,
                "settings or secret changed after restart")
        general_gate(record(query("after_restart", "FreeBSD documentation", domain="freebsd.org")))
        mark("restart")
        report["resources"] = base.resources(cid)
        report["status"] = "passed"
        report["settings_sha256"] = hashlib.sha256(new).hexdigest()
        report["completed_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        base.save_receipt(report)
        print("C002Q_APPLY_OK", flush=True)
        return 0
    except EXCEPTIONS as exc:
        report.update(status="failed", failed_stage=stage, error_type=type(exc).__name__)
        if isinstance(exc, base.GateError):
            report["reason"] = str(exc)
        if changed:
            try:
                replace_settings(old, st)
                base.compose("restart", "core", timeout=120)
                base.smoke.ready()
                base.inspect_core()
                require(SETTINGS.read_bytes() == old and base.fingerprint()[0] == secret_hash,
                        "rollback configuration mismatch")
                report["rollback"] = "baseline_restored"
            except EXCEPTIONS:
                report["rollback"] = "failed_operator_review_required"
        else:
            report["rollback"] = "not_modified"
        base.save_receipt(report)
        print(json.dumps(report, sort_keys=True), flush=True)
        return 1

def verify():
    base.RECEIPT = RECEIPT
    revision = base.check_target()
    st = base.RECEIPT.lstat()
    require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022,
            "untrusted receipt")
    require(st.st_size <= 16384, "receipt exceeds limit")
    report = json.loads(base.RECEIPT.read_text())
    require(report.get("revision") == revision and report.get("checkpoint") == "C002Q"
            and report.get("image") == base.image_ref(),
            "receipt metadata differs")
    print(json.dumps(report, sort_keys=True), flush=True)
    require(report.get("status") == "passed", "operator deployment failed")
    require(report.get("settings_sha256") == hashlib.sha256(CANDIDATE.read_bytes()).hexdigest(),
            "receipt settings digest differs")
    required = ("preflight_offline_tests", "settings_and_ports", "all_configured_providers",
                "general_quality", "restart")
    require(all(report.get("checks", {}).get(k) is True for k in required), "missing gate evidence")
    base.smoke.ready()
    config_gate()
    base.nonloopback_closed()
    individual_gate(query("independent_wikipedia", "FreeBSD", engine="wikipedia"))
    general_gate(query("independent_general", "Debian security updates", domain="debian.org"))
    print("C002Q_INDEPENDENT_OK", flush=True)
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("apply", "verify"))
    args = parser.parse_args()
    try:
        return apply() if args.action == "apply" else verify()
    except EXCEPTIONS as exc:
        print("C002Q_FAILED", str(exc) if isinstance(exc, base.GateError) else type(exc).__name__, flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())

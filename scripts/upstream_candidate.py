#!/usr/bin/env python3
"""C002U: test an official upstream SearXNG maintenance image in a disposable canary."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile
import time

import wikimedia_native as w

base, quality = w.base, w.quality
SOURCE_REV = "8db8dcca1d56edcc537a5094384b6d32fa264ae4"
IMAGE_REPO = "ghcr.io/searxng/searxng"
TAG = IMAGE_REPO + ":2026.12.6-8db8dcca1"
PIN = IMAGE_REPO + "@sha256:14f88ab9eea04b0ac5466d9b55bb6d8bb0cc513b016e24cc126fc095636ed583"
RECEIPT = Path("/var/lib/tethys-search/acceptance/C002U.json")
WD_RECEIPT = Path("/var/lib/tethys-search/acceptance/C002WD.json")
WD_REV = "9ca45d014a099361c8c2a3a23e2713180a2e38d1"
UPSTREAM_COMPOSE = base.DEPLOY / "compose.upstream.yml"
ROLLBACK_COMPOSE = base.DEPLOY / "compose.rollback-c002.yml"
OLD_PIN = "ghcr.io/searxng/searxng:2026.12.4-e734a72f5@sha256:aec94a68730c42e7c9466490de4ebeb32c1285fda5047dcb50db8e8686d39eb5"
EXCEPTIONS = quality.EXCEPTIONS

def image_identity(data):
    base.require(isinstance(data, list) and len(data) == 1, "unexpected image metadata")
    obj = data[0]
    labels = obj.get("Config", {}).get("Labels") or {}
    base.require(labels.get("org.opencontainers.image.revision") == SOURCE_REV,
                 "upstream source revision mismatch")
    base.require(obj.get("Os") == "linux" and obj.get("Architecture") == "amd64",
                 "candidate image platform mismatch")
    refs = [r for r in obj.get("RepoDigests", []) or []
            if isinstance(r, str) and re.fullmatch(re.escape(IMAGE_REPO) + r"@sha256:[0-9a-f]{64}", r)]
    base.require(len(set(refs)) == 1, "unique official repository digest unavailable")
    ident = obj.get("Id", "")
    base.require(isinstance(ident, str) and re.fullmatch(r"sha256:[0-9a-f]{64}", ident),
                 "invalid image id")
    return {"source_revision": SOURCE_REV, "image": refs[0], "image_id": ident}

def registry():
    # A specific official release only: no latest, custom patches, or alternative registry.
    base.run(["docker", "pull", "--platform", "linux/amd64", PIN], timeout=300)
    info = image_identity(json.loads(base.run(["docker", "image", "inspect", PIN])))
    base.require(info["image"] == PIN, "registry digest mismatch")
    pinned = image_identity(json.loads(base.run(["docker", "image", "inspect", info["image"]])))
    base.require(pinned == info, "digest resolves to different image")
    return info

def web_probe(engine, query, lang="en"):
    start = time.monotonic()
    obj = quality.get_json("/search", {"q": query, "format": "json",
                                      "language": lang, "engines": engine})
    rows, errors = obj.get("results"), obj.get("unresponsive_engines")
    base.require(isinstance(rows, list) and isinstance(errors, list), "invalid search schema")
    valid, foreign = 0, 0
    urls = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        names = quality.provenance(r)
        if names - {engine}:
            foreign += 1
        url = r.get("url")
        if (names == {engine} and isinstance(url, str)
                and isinstance(r.get("title"), str) and r["title"].strip()):
            from urllib.parse import urlsplit
            try:
                p = urlsplit(url)
                if p.scheme in ("http", "https") and p.hostname:
                    urls.add(url)
            except ValueError:
                pass
    valid = len(urls)
    foreign_errors = sum(not isinstance(e, (list, tuple)) or not e or e[0] != engine
                         for e in errors)
    return {"engine": engine, "language": lang, "results": valid,
            "foreign_results": foreign, "foreign_errors": foreign_errors,
            "unresponsive": len(errors), "error_classes": [
                w.error_class(e[1]) for e in errors if isinstance(e, (list, tuple))
                and len(e) > 1 and e[0] == engine],
            "elapsed_ms": round((time.monotonic()-start)*1000),
            "status": "ok" if valid and not foreign and not errors else "failed"}

def canary_port(obj):
    ports = obj.get("NetworkSettings", {}).get("Ports", {})
    active = {k:v for k,v in ports.items() if v}
    base.require(set(active) == {"8080/tcp"} and len(active["8080/tcp"]) == 1,
                 "unexpected canary ports")
    bind = active["8080/tcp"][0]
    base.require(bind.get("HostIp") == "127.0.0.1", "canary not loopback-only")
    port = int(bind["HostPort"])
    base.require(1024 <= port <= 65535 and port != 8080, "invalid canary port")
    return port

def validate_compose():
    original = ROLLBACK_COMPOSE.read_text()
    expected = original.replace("image: " + OLD_PIN, "image: " + PIN)
    base.require(expected != original and UPSTREAM_COMPOSE.read_text() == expected,
                 "upstream compose differs beyond reviewed image")
 
def promote():
    validate_compose()
    base.run(["docker","compose","-f",str(UPSTREAM_COMPOSE),"up","-d",
              "--no-deps","--force-recreate","--pull","never","core"],timeout=180)
    base.smoke.ready()
    return base.inspect_core(expected_image=PIN)

def apply():
    base.RECEIPT = RECEIPT
    base.require(os.geteuid() == 0, "operator sudo required")
    base.require(base.image_ref() == OLD_PIN, "historical migration already canonicalized; do not reapply")
    report = {"checkpoint":"C002U", "revision":base.check_target(), "status":"in_progress",
              "production_changed":False, "google_accepted":False, "ddg_accepted":False}
    base.save_receipt(report)
    stage, candidate_id = "offline_tests", None
    original_base = base.smoke.BASE
    original = None
    production = None
    promotion_started = False
    try:
        p = subprocess.run(["/usr/bin/python3", str(base.ROOT/"scripts/offline_check.py")],
                           capture_output=True, text=True, timeout=45)
        report["offline_test_summary"] = json.loads(p.stdout)
        base.require(p.returncode == 0 and report["offline_test_summary"]["status"] == "passed",
                     "offline tests failed")
        stage = "preflight"
        base.smoke.ready()
        production = base.inspect_core(expected_image=OLD_PIN)
        original = base.fingerprint()
        live = json.loads(base.run(["docker", "inspect", production]))[0]
        network_names = list(live.get("NetworkSettings", {}).get("Networks", {}))
        base.require(network_names == [base.PROJECT + "_default"],
                     "unexpected production network; refusing candidate")
        network = network_names[0]
        st = WD_RECEIPT.lstat()
        base.require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022
                     and st.st_size <= 16384, "invalid C002WD receipt")
        wd = json.loads(WD_RECEIPT.read_text())
        base.require(wd.get("status") == "passed" and wd.get("revision") == WD_REV
                     and wd.get("image") == OLD_PIN, "previous Wikimedia receipt differs")
        settings = quality.SETTINGS.read_bytes()
        settings_stat = quality.SETTINGS.lstat()
        validate_compose()
        base.require(hashlib.sha256(settings).hexdigest() == wd.get("settings_sha256"),
                     "working settings digest changed")
        base.require(shutil.disk_usage("/").free >= 4*1024**3, "insufficient disk")
        stage = "registry"
        report["candidate"] = registry()
        base.save_receipt(report)
        stage = "canary"
        # Separate config, secret and cache; do not mount or change live service files.
        with tempfile.TemporaryDirectory(prefix="tethys-c002u-") as raw:
            root = Path(raw)
            config = root/"config"
            config.mkdir(mode=0o755)
            (config/"settings.yml").write_bytes(settings)
            (config/"settings.yml").chmod(0o644)
            env = root/"secret.env"
            env.write_text("SEARXNG_SECRET=" + secrets.token_hex(32) + "\n")
            env.chmod(0o600)
            try:
                candidate_id = base.run(["docker","create","--platform","linux/amd64",
                    "--memory","1536m","--network",network,
                    "--publish","127.0.0.1::8080","--env-file",str(env),
                    "--mount",f"type=bind,src={config},dst=/etc/searxng",
                    "--volume","/var/cache/searxng",
                    "--label","org.tethys-search.checkpoint=C002U",
                    report["candidate"]["image"]], timeout=60)
                base.require(re.fullmatch(r"[0-9a-f]{64}", candidate_id), "invalid canary id")
                base.run(["docker","start",candidate_id], timeout=60)
                obj = json.loads(base.run(["docker","inspect",candidate_id]))[0]
                base.require(list(obj.get("NetworkSettings", {}).get("Networks", {})) == [network],
                             "candidate network mismatch")
                base.require(obj.get("Image") == report["candidate"]["image_id"],
                             "canary image mismatch")
                base.require(obj.get("HostConfig",{}).get("Memory") == 1536*1024**2,
                             "canary memory limit mismatch")
                base.smoke.BASE = "http://127.0.0.1:" + str(canary_port(obj))
                base.smoke.ready()
                report["candidate_inventory"] = w.inventory_gate()
                base.require(report["candidate_inventory"]["wikidata_loaded"],"Wikidata not loaded")
                stage = "wikimedia_regression"
                w.wiki_gate(report)
                wd_row = w.wiki_probe("wikidata","FreeBSD","en")
                report["wikidata"] = wd_row
                base.require(wd_row["status"] == "ok", "candidate Wikidata regression")
                stage = "existing_provider_regression"
                for engine in ("bing","brave"):
                    row = web_probe(engine,"FreeBSD documentation")
                    report.setdefault("existing_providers",[]).append(row)
                    base.require(row["status"] == "ok", "candidate existing provider regression: " + engine)
                stage = "ddg_single_probe"
                # Upstream maintenance fix only. If refused, stop; no alternate
                # exit, challenge automation, custom identity, or repeated retries.
                first = web_probe("duckduckgo", "FreeBSD documentation")
                report["duckduckgo"] = [first]
                base.save_receipt(report)
                print(json.dumps(first,sort_keys=True),flush=True)
                if first["status"] == "ok":
                    second = web_probe("duckduckgo","Debian security updates","de")
                    report["duckduckgo"].append(second)
                    print(json.dumps(second,sort_keys=True),flush=True)
                    report["candidate_ddg_passed"] = second["status"] == "ok"
                report["status"] = "candidate_passed" if report.get("candidate_ddg_passed") else "ddg_unresolved"
            finally:
                base.smoke.BASE = original_base
                if candidate_id and re.fullmatch(r"[0-9a-f]{64}", candidate_id):
                    base.run(["docker","rm","-f","-v",candidate_id], timeout=60)
                    candidate_id = None
                    report["canary_removed"] = True
        stage = "production_unchanged"
        base.require(base.inspect_core(expected_image=OLD_PIN) == production and base.fingerprint() == original,
                     "production identity or configuration changed")
        report["production_unchanged_verified"] = True
        base.save_receipt(report)
        if not report.get("candidate_ddg_passed"):
            print(json.dumps(report,sort_keys=True),flush=True)
            return 1
        stage = "promotion"
        promotion_started = True
        report["promotion_started"] = True
        base.save_receipt(report)
        promote()
        base.require(base.fingerprint() == original, "production settings or secret changed")
        stage = "production_regression"
        w.inventory_gate()
        w.wiki_gate()
        row = w.wiki_probe("wikidata","FreeBSD","en")
        report["production_wikidata"] = row
        base.require(row["status"] == "ok", "production Wikidata regression")
        for engine in ("bing","brave","duckduckgo"):
            row = web_probe(engine,"Debian security updates")
            report.setdefault("production_providers",[]).append(row)
            base.save_receipt(report)
            base.require(row["status"] == "ok", "production provider regression: " + engine)
        base.require(base.fingerprint() == original, "production configuration drift")
        base.inspect_core(expected_image=PIN)
        report.update(status="promoted",production_changed=True,ddg_accepted=True,
                      completed_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()))
        base.save_receipt(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 0
    except EXCEPTIONS as exc:
        report.update(status="failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,base.GateError):
            report["reason"] = str(exc)
        base.smoke.BASE = original_base
        if promotion_started:
            try:
                if quality.SETTINGS.read_bytes() != settings:
                    quality.replace_settings(settings,settings_stat)
                base.run(["docker","compose","-f",str(ROLLBACK_COMPOSE),"up","-d","--no-deps","--force-recreate","--pull","never","core"],timeout=180)
                base.smoke.ready()
                base.inspect_core(expected_image=OLD_PIN)
                base.require(base.fingerprint() == original, "rollback configuration mismatch")
                w.inventory_gate()
                w.wiki_gate()
                report["rollback"] = "working_baseline_restored"
                report["production_changed"] = False
                report["ddg_accepted"] = False
            except EXCEPTIONS as rollback_exc:
                report["rollback"] = "failed_operator_review_required"
                report["rollback_error_type"] = type(rollback_exc).__name__
                report["production_changed"] = None
        elif original is not None and production is not None:
            try:
                report["production_unchanged_verified"] = (base.inspect_core() == production
                                                           and base.fingerprint() == original)
            except EXCEPTIONS:
                report["production_unchanged_verified"] = False
        if candidate_id:
            report["canary_cleanup_requires_review"] = True
        base.save_receipt(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 1

def verify():
    revision = base.check_target()
    st = RECEIPT.lstat()
    base.require(stat.S_ISREG(st.st_mode) and st.st_uid == 0 and not st.st_mode & 0o022
                 and st.st_size <= 16384, "invalid C002U receipt")
    report = json.loads(RECEIPT.read_text())
    base.require(report.get("revision") == revision and report.get("checkpoint") == "C002U",
                 "receipt metadata differs")
    print(json.dumps(report,sort_keys=True),flush=True)
    base.smoke.ready()
    base.nonloopback_closed()
    if report.get("status") != "promoted":
        return 1
    base.require(report.get("candidate",{}).get("image") == PIN and
                 report.get("ddg_accepted") is True and report.get("production_changed") is True,
                 "missing promotion evidence")
    w.inventory_gate()
    w.wiki_gate()
    row = web_probe("duckduckgo","Python documentation")
    print(json.dumps(row,sort_keys=True),flush=True)
    base.require(row["status"] == "ok", "independent DuckDuckGo query failed")
    print("C002U_INDEPENDENT_OK",flush=True)
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("registry","apply","verify"))
    args = parser.parse_args()
    try:
        if args.action == "registry":
            print(json.dumps(registry(),sort_keys=True),flush=True)
            return 0
        return verify() if args.action == "verify" else apply()
    except EXCEPTIONS as exc:
        print("C002U_FAILED",str(exc) if isinstance(exc,base.GateError) else type(exc).__name__,flush=True)
        return 1

if __name__ == "__main__":
    sys.exit(main())

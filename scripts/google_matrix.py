#!/usr/bin/env python3
"""C002G: one bounded native acceptance probe plus ten-candidate evidence matrix."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

import upstream_candidate as u

base, quality, w = u.base, u.quality, u.w
RECEIPT = Path("/var/lib/tethys-search/acceptance/C002G.json")
U_RECEIPT = Path("/var/lib/tethys-search/acceptance/C002U.json")
U_REV = "37a634c34445261c148fb44c57868966dd2da5a7"
MATRIX = base.ROOT / "docs/google-candidates.json"
GOOGLE_BLOB = "afa863a4f9a7e5ae680a0e76e39df228a24d1a56"
EXCEPTIONS = quality.EXCEPTIONS

def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def matrix():
    rows = json.loads(MATRIX.read_text())
    base.require(isinstance(rows,list) and len(rows)==10 and
                 len({r["id"] for r in rows})==10, "invalid candidate matrix")
    return rows

def inventory():
    cfg = quality.get_json("/config")
    rows = cfg.get("engines")
    base.require(isinstance(rows,list),"invalid engine inventory")
    return {r["name"]: bool(r.get("enabled")) for r in rows
            if isinstance(r,dict) and isinstance(r.get("name"),str)}

def check_receipt():
    st = U_RECEIPT.lstat()
    base.require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode & 0o022
                 and st.st_size<=32768,"invalid promotion receipt")
    old=json.loads(U_RECEIPT.read_text())
    base.require(old.get("revision")==U_REV and old.get("status")=="promoted"
                 and old.get("ddg_accepted") is True
                 and old.get("candidate",{}).get("image")==u.PIN,"promotion evidence differs")
    base.require(hashlib.sha256(quality.SETTINGS.read_bytes()).hexdigest()==
                 hashlib.sha256(w.base.DEPLOY.joinpath("settings.wikidata.yml.example").read_bytes()).hexdigest(),
                 "active Wikimedia config differs")

def source_gate(cid):
    p=subprocess.run(["docker","exec",cid,"cat",
                     "/usr/local/searxng/searx/engines/google.py"],
                     capture_output=True,timeout=10)
    base.require(p.returncode==0 and 0<len(p.stdout)<256*1024,"native source unavailable")
    digest=git_blob(p.stdout)
    base.require(digest==GOOGLE_BLOB,"native source does not match reviewed blob")
    return digest

def native_probe_once(probe):
    first=probe("google","FreeBSD documentation","en")
    rows=[first]
    if first["status"]=="ok":
        rows.append(probe("google","Debian security updates","de"))
    return rows

def accepted(rows):
    return len(rows)==2 and all(r.get("status")=="ok" and r.get("results",0)>0 and
                               not r.get("foreign_errors") and not r.get("foreign_results") and
                               not r.get("unresponsive") for r in rows)

def fill_matrix(inv, native, digest):
    info={
        "native":{"status":"live_pass" if accepted(native) else "live_not_accepted",
                  "source_blob":digest,"queries":native},
        "ddgs":{"status":"not_applicable","reason":"upstream_google_disabled_in_9_16_1"},
        "googler":{"status":"external_ci_separate","reason":"archived_cli"},
        "python":{"status":"external_ci_separate","reason":"parser_fixture_only"},
        "openserp":{"status":"external_ci_separate","reason":"parser_fixture_only"},
        "whoogle":{"status":"not_applicable","reason":"upstream_end_of_life"},
        "startpage":{"status":"not_tested","loaded":"startpage" in inv,
                     "enabled":inv.get("startpage",False),"reason":"inactive_upstream_or_separate_provider"},
        "ecosia":{"status":"not_tested","loaded":"ecosia" in inv,
                  "enabled":inv.get("ecosia",False),"reason":"separate_provider_not_google_provenance"},
        "cse":{"status":"not_tested","reason":"no_approved_personal_api_credentials",
               "searxng_cse_loaded":"google cse" in inv},
        "partner":{"status":"not_tested","reason":"no_approved_partner_access"}}
    return [dict(id=r["id"],**info[r["id"]]) for r in matrix()]

def apply():
    base.RECEIPT=RECEIPT
    base.require(os.geteuid()==0,"operator sudo required for read-only Docker inspection")
    report={"checkpoint":"C002G","revision":base.check_target(),"status":"in_progress",
            "image":base.image_ref(),"google_accepted":False}
    base.save_receipt(report)
    stage="offline_tests"
    try:
        p=subprocess.run(["/usr/bin/python3",str(base.ROOT/"scripts/offline_check.py")],
                         capture_output=True,text=True,timeout=45)
        report["offline_test_summary"]=json.loads(p.stdout)
        base.require(p.returncode==0 and report["offline_test_summary"]["status"]=="passed",
                     "offline tests failed")
        stage="preflight"
        check_receipt()
        base.smoke.ready()
        cid=base.inspect_core()
        original=base.fingerprint()
        digest=source_gate(cid)
        inv=inventory()
        base.require("google" in inv,"native Google not loaded")
        stage="control_probes"
        # Real accepted engines, explicit selection; no implicit Google fan-out.
        report["controls"]=[u.web_probe(e,"FreeBSD documentation") for e in ("bing","duckduckgo","brave")]
        base.save_receipt(report)
        base.require(all(r["status"]=="ok" for r in report["controls"]),"known working provider regression")
        stage="native_google"
        # One ordinary query on the newly promoted official release. Do not retry
        # an error or change client identity/exit; a second query is acceptance only.
        native=native_probe_once(u.web_probe)
        report["routes"]=fill_matrix(inv,native,digest)
        report["google_accepted"]=accepted(native)
        stage="unchanged"
        base.require(base.inspect_core()==cid and base.fingerprint()==original,
                     "core configuration or identity changed")
        report["production_unchanged"]=True
        report["status"]="google_passed" if report["google_accepted"] else "google_unresolved"
        report["completed_utc"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        base.save_receipt(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 0 if report["google_accepted"] else 1
    except EXCEPTIONS as exc:
        report.update(status="failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,base.GateError):report["reason"]=str(exc)
        base.save_receipt(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 1

def verify():
    revision=base.check_target()
    st=RECEIPT.lstat()
    base.require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode & 0o022
                 and st.st_size<=32768,"invalid receipt")
    r=json.loads(RECEIPT.read_text())
    base.require(r.get("revision")==revision and r.get("checkpoint")=="C002G"
                 and r.get("image")==base.image_ref(),"receipt mismatch")
    base.smoke.ready()
    base.nonloopback_closed()
    print(json.dumps(r,sort_keys=True),flush=True)
    return 0 if r.get("status")=="google_passed" else 1

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("apply","verify"))
    args=parser.parse_args()
    return apply() if args.action=="apply" else verify()

if __name__=="__main__":
    try:sys.exit(main())
    except EXCEPTIONS as exc:
        print("C002G_FAILED",type(exc).__name__,flush=True)
        sys.exit(1)

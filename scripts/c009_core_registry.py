#!/usr/bin/env python3
"""Verify registered native tool source inside Core; no registry writes."""
import argparse
import hashlib
import json
import os
import re
import subprocess as sp
import sys
from build_owui_tool import ROOT,build

def need(ok,code):
    if not ok:
        raise ValueError(code)

def git(*args):
    r=sp.run(["git","-C",str(ROOT),*args],capture_output=True,timeout=30)
    need(r.returncode==0,"git_check_failed")
    return r.stdout.decode().strip()

def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--diagnose",action="store_true")
    a=parser.parse_args()
    report={"checkpoint":"C009CoreRegistry","revision":a.revision,
            "status":"registry_review_required"}
    try:
        need(os.geteuid()==0,"root_required")
        need(re.fullmatch(r"[a-f0-9]{40}",a.revision) is not None,"revision_format")
        need(git("rev-parse","HEAD")==a.revision and not git("status","--porcelain","--untracked-files=all"),
             "checkout_dirty_or_wrong_pin")
        code,_=build()
        expected={"exact":digest(code),"normalized":digest(code.replace("\r\n","\n").rstrip("\n"))}
        if a.diagnose:
            expected["source"]=code
        helper=(ROOT/"deploy/open-webui/registry_check.py").read_text()
        need(len(helper.encode())<=256*1024,"helper_budget")
        p=sp.run(["docker","inspect","--format","{{json .State.Running}}","open-webui"],
                 capture_output=True,timeout=20)
        need(p.returncode==0 and p.stdout.strip()==b"true","container_not_running")
        p=sp.run(["docker","exec","-i","-w","/app/backend","open-webui","python3","-I","-B","-c",helper],
                 input=json.dumps(expected).encode(),capture_output=True,timeout=20)
        prefix=b"TETHYS_C009_REGISTRY "
        rows=[x for x in p.stdout.splitlines() if x.startswith(prefix)]
        need(len(rows)==1 and len(rows[0])<=4096,"container_receipt_missing")
        row=json.loads(rows[0][len(prefix):])
        need(isinstance(row,dict) and row.get("checkpoint")==report["checkpoint"],"container_receipt_invalid")
        report.update(row)
        if p.returncode!=0:
            report["status"]="registry_review_required"
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        report["error"]=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)) else "host_check_failed"
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="registered_source_verified" else 1

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Run the product smoke using the existing Core container client config.

Operator-selected exact checkout, fixed container and fixed public probes.
No SSH/SCP, no exported credentials or config, no registry mutation.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
from build_owui_tool import ROOT,build
from c006_c007_owui_setup import smoke_source

def need(ok,code):
    if not ok:
        raise ValueError(code)

def git(*args):
    r=sp.run(["git","-C",str(ROOT),*args],capture_output=True,timeout=30)
    need(r.returncode==0,"git_check_failed")
    return r.stdout.decode().strip()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--profiles",action="store_true")
    args=parser.parse_args()
    report={"checkpoint":"C008ProductNativeCheck","revision":args.revision,"status":"owui_smoke_failed"}
    try:
        need(os.geteuid()==0,"root_required")
        need(re.fullmatch(r"[a-f0-9]{40}",args.revision) is not None,"revision_format")
        need(git("rev-parse","HEAD")==args.revision and not git("status","--porcelain","--untracked-files=all"),"checkout_dirty_or_wrong_pin")
        code,_=build()
        smoke=(ROOT/"deploy/open-webui/profile_smoke.py").read_text() if args.profiles else smoke_source()
        raw=json.dumps({"code":code,"smoke":smoke,"mode":"profiles" if args.profiles else "standard"},ensure_ascii=False,separators=(",",":")).encode()
        need(len(raw)<=512*1024,"bundle_size")
        p=sp.run(["docker","inspect","open-webui"],capture_output=True,timeout=20)
        need(p.returncode==0,"container_inspect")
        info=json.loads(p.stdout)[0]
        need(info["State"]["Running"] is True,"container_stopped")
        need(any(m.get("Destination")=="/app/backend/data" and m.get("RW") is True for m in info.get("Mounts",[])),"data_mount_required")
        helper=(ROOT/"deploy/open-webui/product_check.py").read_text()
        p=sp.run(["docker","exec","-i","-e","ENABLE_DB_MIGRATIONS=False","-w","/app/backend","open-webui","python3","-B","-c",helper],input=raw,capture_output=True,timeout=680)
        prefix=b"TETHYS_PRODUCT_NATIVE_CHECK "
        rows=[x for x in p.stdout.splitlines() if x.startswith(prefix)]
        need(len(rows)==1 and len(rows[0])<=16384,"container_receipt_missing")
        result=json.loads(rows[0][len(prefix):])
        need(result.get("checkpoint")==report["checkpoint"],"container_receipt_invalid")
        report.update(result)
        if p.returncode!=0:
            report["status"]="owui_smoke_failed"
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        report["error"]=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)) else "host_check_failed"
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("owui_client_ready","owui_client_ready_media_review") else 1

if __name__=="__main__":
    sys.exit(main())

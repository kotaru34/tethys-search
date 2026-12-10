#!/usr/bin/env python3
"""Upgrade only the existing native Tethys Search Tool, using pinned code.
No secrets exported, no container restart, no model settings or other tools.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
from build_owui_tool import ROOT,build,PARTS
from c006_c007_owui_setup import smoke_source

OLD="b7003c134e6ac0da90e993f277ce5267d166c4cd"
def need(ok,code):
    if not ok:
        raise ValueError(code)

def git(*args):
    r=sp.run(["git","-C",str(ROOT),*args],capture_output=True,timeout=40)
    need(r.returncode==0,"git_check_failed")
    return r.stdout.decode()

def historical_source(revision):
    # Reconstruct the prior deterministic single-file import without
    # executing the historical builder or any application code.
    values={}
    for n in ast.parse(git("show",revision+":scripts/build_owui_tool.py")).body:
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ("HEADER","PARTS"):
            values[n.targets[0].id]=ast.literal_eval(n.value)
    need(set(values)=={"HEADER","PARTS"},"old_build_constants")
    chunks=[values["HEADER"]]
    for rel in values["PARTS"]:
        need(isinstance(rel,str) and not Path(rel).is_absolute() and ".." not in Path(rel).parts,"old_build_path")
        source=git("show",revision+":"+rel).replace("\r\n","\n").replace("\r","\n")
        lines=source.splitlines(keepends=True)
        for n in ast.parse(source).body:
            if isinstance(n,ast.ImportFrom) and (n.level or (n.module or "").startswith("tethys_")) or (
                isinstance(n,ast.Expr) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and n.lineno==1):
                for i in range(n.lineno-1,n.end_lineno):
                    lines[i]=""
        chunks.append("\n# "+rel+"\n"+"".join(lines).strip()+"\n")
    code="\n".join(chunks)
    compile(code,"old_tethys_search.py","exec")
    return code

def normalized_source(code):
    # Exact upstream v0.13.4 replace_imports mapping. No AST-based
    # equivalence or arbitrary live code is accepted as a prior version.
    for old,new in (("from utils","from open_webui.utils"),("from apps","from open_webui.apps"),
                    ("from main","from open_webui.main"),("from config","from open_webui.config")):
        code=code.replace(old,new)
    return code

def historical_hashes():
    revisions=git("log","--format=%H","--max-count=40","HEAD","--",
                  "scripts/build_owui_tool.py",*PARTS).splitlines()
    result={}
    for rev in dict.fromkeys([OLD,*revisions]):
        if not re.fullmatch(r"[a-f0-9]{40}",rev):
            continue
        try:
            code=normalized_source(historical_source(rev))
        except (ValueError,SyntaxError,KeyError):
            continue
        for variant in (code,code.rstrip("\n"),code.rstrip("\n")+"\n"):
            result.setdefault(hashlib.sha256(variant.encode("utf-8")).hexdigest(),rev)
    need(bool(result),"historical_source_catalog")
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("inspect","apply","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008OW19","status":"update_failed"}
    try:
        need(os.geteuid()==0,"root_required")
        need(re.fullmatch(r"[a-f0-9]{40}",args.revision) is not None,"invalid_revision")
        need(git("rev-parse","HEAD").strip()==args.revision and not git("status","--porcelain"),"checkout_dirty_or_wrong_pin")
        code,_=build()
        known=historical_hashes()
        payload={"action":args.action,"revision":args.revision,"code":code,
                 "known_sources":known,"formatted_prior":{"revision":OLD,"source":historical_source(OLD)},"smoke":smoke_source()}
        raw=json.dumps(payload,ensure_ascii=False,separators=(",",":")).encode()
        need(len(raw)<=512*1024,"payload_budget")
        p=sp.run(["docker","inspect","open-webui"],capture_output=True,timeout=20)
        need(p.returncode==0,"container_inspect")
        info=json.loads(p.stdout)[0]
        need(info["State"]["Running"] is True,"container_stopped")
        need(any(m.get("Destination")=="/app/backend/data" and m.get("RW") is True for m in info.get("Mounts",[])),"data_mount_required")
        helper=(ROOT/"deploy/open-webui/native_update.py").read_text()
        p=sp.run(["docker","exec","-i","-e","ENABLE_DB_MIGRATIONS=False","-w","/app/backend","open-webui","python3","-B","-c",helper],input=raw,capture_output=True,timeout=420)
        # Never publish process stderr or raw stdout: imports can log private
        # application context. Only one fixed-prefix bounded JSON receipt.
        rows=[x for x in p.stdout.splitlines() if x.startswith(b"TETHYS_UPDATE_RECEIPT ")]
        need(len(rows)==1 and len(rows[0])<8192,"container_receipt_missing")
        result=json.loads(rows[0].split(b" ",1)[1])
        need(result.get("checkpoint")=="C008OW19","container_receipt_invalid")
        report=result
        need(p.returncode==0,"container_update_failed")
    except (Exception,KeyboardInterrupt) as exc:
        report.setdefault("error_type",type(exc).__name__)
        if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)):
            report.setdefault("error",str(exc))
        if report["status"] in ("updated","already_current","inspection_ready","rolled_back") and "error" in report:
            report["status"]="update_review_required"
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("updated","already_current","inspection_ready","rolled_back") else 1

if __name__=="__main__":
    sys.exit(main())

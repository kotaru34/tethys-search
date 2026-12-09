#!/usr/bin/env python3
"""One workstation run. Ordinary interactive SSH/sudo; no new SSH routes.
Temporary private files only, no secrets on terminal or in argv.
"""
import argparse
import ast
import json
import os
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys
import tempfile
from build_owui_tool import build,ROOT

SSH=["ssh","-4","-o","StrictHostKeyChecking=yes","-o","ForwardAgent=no","-o","ClearAllForwardings=yes","-o","ConnectTimeout=15"]
SCP=["scp","-4","-q","-o","StrictHostKeyChecking=yes","-o","ForwardAgent=no","-o","ConnectTimeout=15"]

def need(ok,code):
    if not ok:
        raise ValueError(code)

def target(value):
    need(re.fullmatch(r"(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9_.-]*",value) is not None,"ssh_target_format")
    return value

def execute(args,**kw):
    p=sp.run(args,**kw)
    need(p.returncode==0,"ssh_or_command_failed")
    return p

def remote_dir(host):
    p=execute(SSH+["-T",host,"umask 077; mktemp -d /tmp/tethys-owui-XXXXXXXXXX"],stdout=sp.PIPE,timeout=120)
    value=p.stdout.decode().strip()
    need(re.fullmatch(r"/tmp/tethys-owui-[A-Za-z0-9]{10}",value) is not None,"temporary_path")
    return value

def command(host,args):
    cmd=" ".join(shlex.quote(s) for s in args)
    remote='if [ "$(id -u)" = 0 ]; then exec '+cmd+'; else exec sudo '+cmd+'; fi'
    # Terminal is only for SSH/sudo password prompts and sanitized receipt.
    # No credential bundle is written to its stdout.
    execute(SSH+["-tt",host,remote],timeout=900)

def upload(host,directory,files):
    execute(SCP+[str(f) for f in files]+[host+":"+directory+"/"],timeout=180)

def cleanup(host,directory):
    if directory:
        try:
            p=sp.run(SSH+["-T",host,"rm -rf -- "+shlex.quote(directory)],timeout=120)
            return p.returncode==0
        except (OSError,sp.TimeoutExpired):
            return False
    return True

def smoke_source():
    source=(ROOT/"src/tethys_remote/toolkit.py").read_text()
    fixture=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="pdf_fixture")
    return ast.get_source_segment(source,fixture)+"\n"+(ROOT/"deploy/open-webui/native_smoke.py").read_text()

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--search-ssh",required=True)
    p.add_argument("--ai-ssh",required=True)
    p.add_argument("--revision",required=True)
    p.add_argument("--container",default="open-webui")
    p.add_argument("--out",type=Path,default=Path("owui-import"))
    a=p.parse_args()
    report={"checkpoint":"C008OW","status":"owui_workstation_failed"}
    search_dir=ai_dir=None
    stage="local"
    try:
        need(os.isatty(0),"interactive_terminal_required")
        os.umask(0o077)
        search,ai=target(a.search_ssh),target(a.ai_ssh)
        need(search!=ai,"distinct_hosts_required")
        need(re.fullmatch(r"[a-f0-9]{40}",a.revision) is not None,"revision_format")
        head=execute(["git","-C",str(ROOT),"rev-parse","HEAD"],stdout=sp.PIPE,timeout=20).stdout.decode().strip()
        dirty=execute(["git","-C",str(ROOT),"status","--porcelain","--untracked-files=no"],stdout=sp.PIPE,timeout=20).stdout
        need(head==a.revision and not dirty,"checkout_revision_or_dirty")
        code,record=build()
        a.out.mkdir(parents=True,exist_ok=True)
        (a.out/"tethys_search.json").write_text(record)
        with tempfile.TemporaryDirectory(prefix="tethys-owui-") as tmp:
            tmp=Path(tmp)
            stage="search_export"
            search_dir=remote_dir(search)
            upload(search,search_dir,[ROOT/"scripts/c006_c007_owui_export.py"])
            command(search,["/usr/bin/python3","-B",search_dir+"/c006_c007_owui_export.py",search_dir+"/connection.json"])
            execute(SCP+[search+":"+search_dir+"/connection.json",str(tmp/"connection.json")],timeout=120)
            need(cleanup(search,search_dir),"search_cleanup_failed")
            search_dir=None
            stage="ai_install"
            bundle={"connection":json.loads((tmp/"connection.json").read_bytes()),"code":code,"smoke":smoke_source()}
            raw=json.dumps(bundle,separators=(",",":")).encode()
            need(len(raw)<=512*1024,"bundle_size")
            (tmp/"connection.json").unlink()
            (tmp/"bundle.json").write_bytes(raw)
            del bundle,raw
            ai_dir=remote_dir(ai)
            upload(ai,ai_dir,[tmp/"bundle.json",ROOT/"scripts/c006_c007_owui_host_install.py",ROOT/"deploy/open-webui/container_install.py"])
            (tmp/"bundle.json").unlink()
            command(ai,["/usr/bin/python3","-B",ai_dir+"/c006_c007_owui_host_install.py",a.container,ai_dir])
            report["status"]="owui_workstation_ready"
            report["import_file"]=str(a.out/"tethys_search.json")
    except (OSError,ValueError,TypeError,KeyError,sp.TimeoutExpired) as exc:
        report.update(stage=stage,error_type=type(exc).__name__,error=str(exc) if isinstance(exc,ValueError) else "setup_failed")
    finally:
        if search_dir:
            report["search_temp_removed"]=cleanup(a.search_ssh,search_dir)
        if ai_dir:
            report["ai_temp_removed"]=cleanup(a.ai_ssh,ai_dir)
        if any(report.get(k) is False for k in ("search_temp_removed","ai_temp_removed")):
            report["status"]="owui_cleanup_review_required"
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"]=="owui_workstation_ready" else 1

if __name__=="__main__":
    sys.exit(main())

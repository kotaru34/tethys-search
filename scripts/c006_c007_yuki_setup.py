#!/usr/bin/env python3
"""Operator-workstation bridge. Uses existing SSH identities only.
No SSH between servers, no files containing credentials on workstation,
no secrets in argv, stdout/stderr or Git. Requires existing root/noninteractive sudo.
"""
import argparse
import base64
import json
from pathlib import Path
import re
import shlex
import subprocess as sp
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from tethys_remote.search_web import TOOL

CLIENT_FILES={
    "search.py":"deploy/yuki/search/search.py",
    "SKILL.md":"deploy/yuki/search/SKILL.md",
    "registration.json":"deploy/yuki/search/registration.json",
    **{"src/tethys_remote/"+n:"src/tethys_remote/"+n for n in ("__init__.py","client.py","quality.py","profile_catalog.py","search_web.py","harness.py","toolkit.py")},
    "src/tethys_evidence/gateway_wire.py":"src/tethys_evidence/gateway_wire.py",
}

def require(ok,code):
    if not ok:
        raise ValueError(code)

def git(*args):
    return sp.check_output(["git","-C",str(ROOT),*args],stderr=sp.DEVNULL,timeout=20).decode().strip()

def remote(target,command,data,timeout):
    require(re.fullmatch(r"(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9_.-]*",target) is not None,"ssh_target_format")
    p=sp.run(["ssh","-4","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=10",
              "-o","ClearAllForwardings=yes","-o","ForwardAgent=no","--",target,command],
             input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    require(len(p.stdout)<=524288,"ssh_response_budget")
    return p.returncode,p.stdout

def root_command(arguments):
    cmd=" ".join(shlex.quote(x) for x in arguments)
    return 'if [ "$(id -u)" = 0 ]; then exec '+cmd+'; else exec sudo -n '+cmd+'; fi'

def bundle(revision,export,toolkit_user):
    require(isinstance(export,dict) and set(export)=={"host","source","files"},"export_schema")
    require(isinstance(export["files"],dict) and set(export["files"])=={"ca.pem","model.secret","consent.secret"},"export_schema")
    files={name:base64.b64encode((ROOT/source).read_bytes()).decode("ascii") for name,source in CLIENT_FILES.items()}
    files["schema.json"]=base64.b64encode((json.dumps(TOOL,ensure_ascii=True,sort_keys=True,indent=2)+"\n").encode()).decode("ascii")
    payload=json.dumps({"revision":revision,"toolkit_user":toolkit_user,"export":export,"code":files},separators=(",",":")).encode()
    require(len(payload)<=524288,"bundle_budget")
    return payload

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--search-ssh",required=True)
    parser.add_argument("--ai-ssh",required=True)
    parser.add_argument("--toolkit-user",required=True)
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008Y","status":"ai_toolkit_setup_failed"}
    stage="local_checkout"
    try:
        require(re.fullmatch(r"[a-f0-9]{40}",args.revision) is not None,"revision_format")
        require(git("rev-parse","HEAD")==args.revision and not git("status","--porcelain","--untracked-files=no"),"checkout_revision_or_dirty")
        require(re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}",args.toolkit_user) is not None,"toolkit_user_format")
        stage="search_export"
        code,raw=remote(args.search_ssh,root_command(["/usr/bin/python3","-B","-"]),
                        (ROOT/"scripts/c006_c007_yuki_export.py").read_bytes(),40)
        require(code==0,"search_export_failed_check_existing_ssh_sudo")
        export=json.loads(raw)
        del raw
        stage="ai_install_smoke"
        program=(ROOT/"scripts/c006_c007_yuki_install.py").read_text()
        payload=bundle(args.revision,export,args.toolkit_user)
        del export
        code,raw=remote(args.ai_ssh,root_command(["/usr/bin/python3","-B","-c",program]),payload,690)
        del payload
        # The installer returns only a receipt. Do not print raw SSH output.
        require(bool(raw),"ai_ssh_or_sudo_failed")
        receipt=json.loads(raw)
        require(isinstance(receipt,dict) and receipt.get("checkpoint")=="C008Y","ai_receipt_schema")
        report=receipt
        if code!=0:
            report["status"]="ai_toolkit_setup_failed"
        print(json.dumps(report,ensure_ascii=False,sort_keys=True),flush=True)
        return 0 if code==0 and report.get("status") in ("ai_toolkit_ready","ai_toolkit_ready_media_review") else 1
    except (OSError,ValueError,KeyError,TypeError,sp.TimeoutExpired,sp.CalledProcessError) as exc:
        report.update(stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,100}",str(exc)):
            report["error"]=str(exc)
        else:
            report["error"]="setup_failed_no_raw_ssh_output"
    print(json.dumps(report,sort_keys=True),flush=True)
    return 1

if __name__=="__main__":
    sys.exit(main())

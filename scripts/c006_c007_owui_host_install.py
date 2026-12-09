#!/usr/bin/env python3
"""Run the candidate from the actual Open WebUI Docker namespace."""
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

def need(ok,code):
    if not ok:
        raise ValueError(code)

def main():
    report={"checkpoint":"C008OW","stage":"ai_host","status":"owui_setup_failed"}
    try:
        need(len(sys.argv)==3,"installer_arguments")
        container=sys.argv[1]
        need(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}",container) is not None,"container_name")
        root=Path(sys.argv[2])
        need(root.parent==Path("/tmp") and re.fullmatch(r"tethys-owui-[A-Za-z0-9]{10}",root.name) is not None,"installer_path")
        p=sp.run(["docker","inspect",container],capture_output=True,timeout=20)
        need(p.returncode==0,"docker_inspect_failed")
        info=json.loads(p.stdout)[0]
        need(info["State"]["Running"] is True,"container_not_running")
        need(any(m.get("Destination")=="/app/backend/data" and m.get("RW") is True for m in info.get("Mounts",[])),"persistent_data_mount_required")
        data=(root/"bundle.json").read_bytes()
        need(1<=len(data)<=512*1024,"bundle_size")
        code=(root/"container_install.py").read_text()
        need(len(code)<=32768,"installer_code_size")
        p=sp.run(["docker","exec","-i","-w","/app/backend",container,"python3","-B","-c",code],
                 input=data,capture_output=True,timeout=680)
        need(1<=len(p.stdout)<=65536,"container_no_receipt")
        result=json.loads(p.stdout)
        need(isinstance(result,dict) and result.get("checkpoint")=="C008OW","container_receipt")
        report=result
        if p.returncode:
            report["status"]="owui_setup_failed"
    except (OSError,ValueError,TypeError,KeyError,IndexError,sp.TimeoutExpired) as exc:
        report["error_type"]=type(exc).__name__
        report["error"]=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)) else "host_install_failed"
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"].startswith("owui_client_ready") else 1

if __name__=="__main__":
    sys.exit(main())

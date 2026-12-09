#!/usr/bin/env python3
"""Read existing Search VM config into an operator-owned temporary file."""
import base64
import ipaddress
import json
import os
from pathlib import Path
import re
import stat
import sys

REV="b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193"
BASE=Path("/etc/tethys-search/ingress")
REMOTE=Path("/etc/tethys-c008-remote")

def need(ok,code):
    if not ok:
        raise ValueError(code)

def read(path,maximum,secret=False):
    st=path.lstat()
    need(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022 and 1<=st.st_size<=maximum,"export_file")
    need(not secret or stat.S_IMODE(st.st_mode)==0o600,"export_secret_permissions")
    with path.open("rb") as f:
        data=f.read(maximum+1)
    need(1<=len(data)<=maximum,"export_size")
    return data

def export_read(path,maximum,label,secret=False):
    try:
        return read(path,maximum,secret)
    except (OSError,ValueError):
        raise ValueError(label+"_export_unavailable") from None

def private(value):
    ip=ipaddress.IPv4Address(value)
    need(any(ip in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")),"export_endpoint")
    return str(ip)

def collect():
    cfg=json.loads(export_read(Path("/etc/tethys-c008/local.json"),4096,"runtime_config"))
    need(cfg.get("revision")==REV,"export_unexpected_runtime")
    op=json.loads(export_read(BASE/"operator.json",8192,"ingress_config"))
    host,source=private(op["bind"]),private(op["ai_source"])
    need(host!=source,"export_endpoint")
    values={"ca.pem":export_read(BASE/"ca.pem",65536,"ca"),"model.secret":export_read(REMOTE/"model.secret",128,"model_secret",True),
            "consent.secret":export_read(REMOTE/"consent.secret",128,"consent_secret",True)}
    for name in ("model.secret","consent.secret"):
        need(re.fullmatch(rb"[A-Za-z0-9_-]{32,128}",values[name].strip()) is not None,"export_secret_format")
    need(values["model.secret"].strip()!=values["consent.secret"].strip(),"export_secret_format")
    return {"host":host,"source":source,"files":{k:base64.b64encode(v).decode("ascii") for k,v in values.items()}}

def main():
    report={"checkpoint":"C008OW","stage":"export","status":"failed"}
    try:
        need(os.geteuid()==0 and len(sys.argv)==2,"export_requires_root")
        p=Path(sys.argv[1])
        uid=int(os.environ.get("SUDO_UID","0"))
        gid=int(os.environ.get("SUDO_GID","0"))
        st=p.parent.lstat()
        need(p.name=="connection.json" and p.parent.parent==Path("/tmp") and re.fullmatch(r"tethys-owui-[A-Za-z0-9]{10}",p.parent.name)
             and stat.S_ISDIR(st.st_mode) and st.st_uid==uid and stat.S_IMODE(st.st_mode)==0o700,"export_destination")
        row=collect()
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        try:
            with os.fdopen(fd,"wb") as f:
                os.fchmod(f.fileno(),0o600)
                os.fchown(f.fileno(),uid,gid)
                f.write(json.dumps(row,separators=(",",":")).encode())
        except Exception:
            p.unlink(missing_ok=True)
            raise
        report["status"]="export_ready"
    except (OSError,ValueError,TypeError,KeyError) as exc:
        report["error"]=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)) else "export_read_failed"
        report["error_type"]=type(exc).__name__
    print(json.dumps(report),flush=True)
    return 0 if report["status"]=="export_ready" else 1

if __name__=="__main__":
    sys.exit(main())

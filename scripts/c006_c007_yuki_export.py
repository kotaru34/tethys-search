#!/usr/bin/env python3
"""Read-only Search VM export to an authorized workstation SSH pipe.
Never run directly into chat/terminal output. No server-to-server SSH.
"""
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

def read(path,maximum,secret=False):
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022 or not 1<=st.st_size<=maximum:
        raise ValueError("export_file")
    if secret and stat.S_IMODE(st.st_mode)!=0o600:
        raise ValueError("export_secret_permissions")
    with path.open("rb") as f:
        data=f.read(maximum+1)
    if not 1<=len(data)<=maximum:
        raise ValueError("export_size")
    return data

def private(value):
    ip=ipaddress.IPv4Address(value)
    if not any(ip in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")):
        raise ValueError("export_endpoint")
    return str(ip)

def main():
    try:
        if os.geteuid()!=0 or sys.stdout.isatty():
            raise ValueError("export_requires_protected_pipe")
        cfg=json.loads(read(Path("/etc/tethys-c008/local.json"),4096))
        if cfg.get("revision")!=REV:
            raise ValueError("export_unexpected_runtime")
        op=json.loads(read(BASE/"operator.json",8192))
        host,source=private(op["bind"]),private(op["ai_source"])
        if host==source:
            raise ValueError("export_endpoint")
        values={"ca.pem":read(BASE/"ca.pem",65536),"model.secret":read(REMOTE/"model.secret",128,True),
                "consent.secret":read(REMOTE/"consent.secret",128,True)}
        for name in ("model.secret","consent.secret"):
            if not re.fullmatch(rb"[A-Za-z0-9_-]{32,128}",values[name].strip()):
                raise ValueError("export_secret_format")
        if values["model.secret"].strip()==values["consent.secret"].strip():
            raise ValueError("export_secret_format")
        print(json.dumps({"host":host,"source":source,"files":{k:base64.b64encode(v).decode("ascii") for k,v in values.items()}},separators=(",",":")),flush=True)
        return 0
    except (OSError,ValueError,TypeError,KeyError):
        # No exception, path, config or secret on stdout/stderr.
        return 1

if __name__=="__main__":
    sys.exit(main())

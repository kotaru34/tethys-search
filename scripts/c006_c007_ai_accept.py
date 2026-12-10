#!/usr/bin/env python3
"""Trusted root operator on AI host only. No permanent credentials or services.
Uses existing authenticated SSH, no SSH host-key bypass, no sudo modification.
"""
import argparse
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import selectors
import time
import subprocess as sp
import sys
import tarfile
import tempfile

from c006_c007_remote_client_smoke import run,read_secret

FILES={
    "etc/tethys-search/ingress/ca.pem":("ca.pem",65536),
    "etc/tethys-search/ingress/operator.json":("operator.json",8192),
    "etc/tethys-c008-remote/model.secret":("model.secret",128),
    "etc/tethys-c008-remote/consent.secret":("consent.secret",128),
}
REMOTE="sudo -n /usr/bin/tar -C / -cf - -- "+" ".join(FILES)
MAX_ARCHIVE=128*1024
PRIVATE=tuple(ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16"))

def require(ok,code):
    if not ok:
        raise ValueError(code)

def unpack(raw,dest):
    require(len(raw)<=MAX_ARCHIVE,"archive_budget")
    found=set()
    with tarfile.open(fileobj=io.BytesIO(raw),mode="r:") as tf:
        for member in tf:
            require(member.name in FILES and member.name not in found and member.isfile(),"archive_member")
            name,limit=FILES[member.name]
            require(1<=member.size<=limit,"archive_member_size")
            source=tf.extractfile(member)
            require(source is not None,"archive_member")
            data=source.read(limit+1)
            require(len(data)==member.size,"archive_member_size")
            fd=os.open(dest/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as out:
                out.write(data)
            found.add(member.name)
    require(found==set(FILES),"archive_incomplete")

def fetch(target):
    # No user-controlled remote command. Strict host verification; uses
    # already configured root SSH identity and known_hosts on AI host.
    require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.-]*",target) is not None,"ssh_target_format")
    p=sp.Popen(["/usr/bin/ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes",
                "-o","ConnectTimeout=10","-o","ClearAllForwardings=yes",
                "-o","ForwardAgent=no","--",target,REMOTE],
               stdin=sp.DEVNULL,stdout=sp.PIPE,stderr=sp.DEVNULL)
    try:
        deadline=time.monotonic()+25
        raw=bytearray()
        with selectors.DefaultSelector() as selector:
            selector.register(p.stdout,selectors.EVENT_READ)
            while True:
                left=deadline-time.monotonic()
                require(left>0 and selector.select(left),"ssh_export_deadline")
                part=os.read(p.stdout.fileno(),min(16384,MAX_ARCHIVE+1-len(raw)))
                if not part:
                    break
                raw.extend(part)
                require(len(raw)<=MAX_ARCHIVE,"archive_budget")
        require(p.wait(timeout=max(0.1,deadline-time.monotonic()))==0,"ssh_export_failed")
        return bytes(raw)
    finally:
        p.stdout.close()
        if p.poll() is None:
            p.kill()
            p.wait()

def endpoint(path):
    cfg=json.loads(path.read_bytes())
    require(isinstance(cfg,dict),"operator_config")
    bind=ipaddress.IPv4Address(cfg["bind"])
    source=ipaddress.IPv4Address(cfg["ai_source"])
    require(bind!=source and all(any(x in net for net in PRIVATE) for x in (bind,source)),"operator_config")
    return str(bind),str(source)

def check_route(host,source):
    p=sp.run(["/usr/sbin/ip","-j","route","get",host],capture_output=True,timeout=10)
    require(p.returncode==0,"route_lookup_failed")
    rows=json.loads(p.stdout)
    require(isinstance(rows,list) and len(rows)==1 and rows[0].get("prefsrc")==source,"ai_source_mismatch")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--search-ssh",required=True,help="existing SSH admin identity, e.g. root@Search-VM")
    parser.add_argument("--operator-trust-confirmed",action="store_true",required=True,
                        help="confirm that the model cannot access this root session, root memory, or temporary credentials")
    args=parser.parse_args()
    report={"checkpoint":"C008-ai-client","status":"ai_client_smoke_failed","checks":{}}
    stage="operator_root"
    try:
        require(os.geteuid()==0,"root_required")
        os.umask(0o077)
        # tmpfs runtime directory, root 0700, no copying to app/model UID.
        with tempfile.TemporaryDirectory(prefix="tethys-ai-accept-",dir="/run") as tmp:
            dest=Path(tmp)
            stage="ssh_export"
            unpack(fetch(args.search_ssh),dest)
            report["checks"]["protected_ssh_export"]=True
            stage="configured_source"
            host,source=endpoint(dest/"operator.json")
            check_route(host,source)
            report["checks"]["configured_ai_source"]=True
            stage="role_credentials"
            model=read_secret(dest/"model.secret")
            consent=read_secret(dest/"consent.secret")
            require(model!=consent,"role_credentials_must_differ")
            stage="tls_smoke"
            checks,probes=run(host,dest/"ca.pem",model,consent)
            report["checks"].update(checks)
            report["probes"]=probes
            require(all(checks.values()) and len(checks)==9,"remote_smoke_failed")
        report["checks"]["temporary_files_removed"]=not dest.exists()
        require(report["checks"]["temporary_files_removed"],"cleanup_failed")
        report["status"]="ai_client_transport_ready_application_binding_pending"
    except Exception as exc:
        report["error_stage"]=stage
        report["error_type"]=type(exc).__name__
        report["error"]="ai_accept_failed"
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"]=="ai_client_transport_ready_application_binding_pending" else 1

if __name__=="__main__":
    sys.exit(main())

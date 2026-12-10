#!/usr/bin/env python3
"""Read-only inventory of the exact accepted C003/C005/C008 boundary.
Reports booleans and public commit digests only, not topology or secrets.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pwd
import stat
import subprocess as sp
import sys

ROOT=Path("/opt/tethys-search-transport")
LOCAL=Path("/opt/tethys-search-evidence")
BASE=Path("/opt/tethys-search")
LOCAL_REV="1fba66fedc54a082f3b7ff4c7cbb0ac10f2758f7"
BASE_REV="adcd6be9f94a769874615bc0720a886d76264f90"
STATE=Path("/etc/tethys-search/ingress")
CONF=Path("/etc/tethys-c008")
SERVICE="tethys-search-ingress.service"
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C.UTF-8","HOME":"/root","PYTHONDONTWRITEBYTECODE":"1"}

def require(ok):
    if not ok:
        raise ValueError("preflight_check")

def cmd(*args):
    return sp.check_output(args,cwd="/",env=ENV,stderr=sp.DEVNULL,timeout=45)

def trusted(path,directory=False):
    st=path.lstat()
    require(st.st_uid==0 and not st.st_mode&0o022 and
            (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)))
    return st

def read(path,maximum):
    require(trusted(path).st_size<=maximum)
    return path.read_bytes()

def check_repo(path,rev=None):
    for p in (path,path/".git",path/"src",path/"scripts"):
        trusted(p,True)
    head=cmd("/usr/bin/git","-C",str(path),"rev-parse","HEAD").decode().strip()
    require(len(head)==40 and all(c in "0123456789abcdef" for c in head))
    require(rev is None or head==rev)
    require(not cmd("/usr/bin/git","-C",str(path),"status","--porcelain","--untracked-files=all").strip())
    return head

def module(name,path):
    trusted(path)
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def main():
    report={"checkpoint":"C008-remote-preflight","checks":{},"status":"remote_preflight_failed"}
    checks=report["checks"]
    def gate(name,fn):
        try:
            require(fn() is not False)
            checks[name]=True
        except Exception:
            checks[name]=False
        return checks[name]
    if os.geteuid()!=0 or Path(__file__).resolve()!=ROOT/"scripts/c006_c007_remote_inspect.py":
        report["error"]="operator_checkout_required"
    elif gate("separate_trusted_checkout",lambda:report.update(revision=check_repo(ROOT))):
        gate("accepted_local_revision",lambda:check_repo(LOCAL,LOCAL_REV))
        gate("accepted_c005_revision",lambda:check_repo(BASE,BASE_REV))
        def local():
            cfg=json.loads(read(CONF/"local.json",4096))
            manifest=json.loads(read(CONF/"installed.json",8192))
            require(cfg["revision"]==manifest["revision"]==LOCAL_REV)
            require(hashlib.sha256(read(CONF/"local.json",4096)).hexdigest()==manifest["config_sha256"])
            expected={f"tethys-c008-{role}.{suffix}" for role in ("gateway","backend") for suffix in ("socket","service")}
            require(set(manifest["units"])==expected)
            for name in expected:
                require(hashlib.sha256(read(Path("/etc/systemd/system")/name,65536)).hexdigest()==manifest["units"][name])
                if name.endswith(".socket"):
                    require(cmd("/usr/bin/systemctl","is-active",name).strip()==b"active")
            for role in ("gateway","model","consent"):
                require(pwd.getpwnam("tethys-c008-"+role).pw_uid==cfg[role+"_uid"]>0)
            require(not os.path.lexists("/run/tethys-c008-backend-fault"))
        if checks["accepted_local_revision"]:
            gate("local_install_manifest",local)
        if checks["accepted_c005_revision"]:
            def c005():
                reply=json.loads(cmd("/usr/bin/python3","-B",str(BASE/"scripts/c005.py"),"verify"))
                return reply.get("status")=="local_fetch_ready_external_gates_pending"
            gate("c005_verify",c005)
            def nginx():
                conf=module("accepted_c003_config",BASE/"scripts/c003_config.py")
                p=json.loads(read(STATE/"operator.json",8192))
                values=conf.inputs(p["bind"],p["edge"],p["family"],p["ai_source"])
                current=read(STATE/"nginx.conf",65536).decode()
                expected=conf.nginx_config(*values)
                require(current==expected)
                sys.path.insert(0,str(ROOT/"src"))
                from tethys_remote.ingress import extend_config
                candidate=extend_config(current,expected,values[0])
                report["baseline_sha256"]=hashlib.sha256(current.encode()).hexdigest()
                report["candidate_sha256"]=hashlib.sha256(candidate.encode()).hexdigest()
                require(cmd("/usr/bin/systemctl","is-active",SERVICE).strip()==b"active")
                cmd("/usr/sbin/nginx","-t","-c",str(STATE/"nginx.conf"))
                return True
            gate("c003_exact_baseline",nginx)
            def firewall():
                result=json.loads(cmd("/usr/sbin/nft","-j","list","table","inet","tethys_c003"))
                return any(x.get("table",{}).get("name")=="tethys_c003" for x in result.get("nftables",[]))
            gate("c003_firewall_table_present",firewall)
        gate("remote_paths_unused",lambda:not any(os.path.lexists(p) for p in
             (Path("/etc/tethys-c008-remote"),Path("/run/tethys-c008-remote"),
              *(Path("/etc/systemd/system")/f"tethys-c008-remote-{role}.{suffix}" for role in ("model","consent") for suffix in ("socket","service")))))
        if all(checks.values()) and len(checks)==8:
            report["status"]="remote_preflight_ready"
    print(json.dumps(report,sort_keys=True))
    return 0 if report["status"]=="remote_preflight_ready" else 1

if __name__=="__main__":
    sys.exit(main())

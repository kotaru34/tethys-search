"""Executed once inside the running Open WebUI container, no DB edits."""
import asyncio
import base64
import hashlib
import importlib.metadata
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import types

LIMIT=512*1024
DATA=Path("/app/backend/data")
NAMES={"ca.pem":65536,"model.secret":128,"consent.secret":128}

def need(ok,code):
    if not ok:
        raise ValueError(code)

def parse(raw):
    need(1<=len(raw)<=LIMIT,"bundle_size")
    row=json.loads(raw)
    need(isinstance(row,dict) and set(row)=={"connection","code","smoke"},"bundle_schema")
    exp=row["connection"]
    need(isinstance(exp,dict) and set(exp)=={"host","source","files"},"connection_schema")
    host=ipaddress.IPv4Address(exp["host"])
    need(any(host in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")),"endpoint")
    need(isinstance(exp["files"],dict) and set(exp["files"])==set(NAMES),"connection_inventory")
    out={}
    for name,maxlen in NAMES.items():
        encoded=exp["files"][name]
        need(isinstance(encoded,str) and len(encoded)<=4*((maxlen+2)//3),"connection_size")
        data=base64.b64decode(encoded,validate=True)
        need(1<=len(data)<=maxlen,"connection_size")
        if name.endswith(".secret"):
            need(re.fullmatch(rb"[A-Za-z0-9_-]{32,128}",data.strip()) is not None,"credential_format")
        out[name]=data
    need(out["model.secret"].strip()!=out["consent.secret"].strip(),"credential_format")
    out["client.json"]=(json.dumps({"host":str(host),"ca":"ca.pem","model_secret":"model.secret","consent_secret":"consent.secret"},sort_keys=True)+"\n").encode()
    for key in ("code","smoke"):
        need(isinstance(row[key],str) and 1<=len(row[key])<=128*1024,"code_budget")
        compile(row[key],"tethys_"+key,"exec")
    return out,row["code"],row["smoke"]

def same_config(path,values):
    if path.is_symlink() or not path.is_dir() or stat.S_IMODE(path.stat().st_mode)!=0o700:
        return False
    if {p.name for p in path.iterdir()}!=set(values):
        return False
    for name,value in values.items():
        p=path/name
        st=p.lstat()
        if not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode)!=0o600 or st.st_size!=len(value) or p.read_bytes()!=value:
            return False
    return True

def write(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as f:
        f.write(data)

def run_smoke(code,smoke_code,path):
    mod=types.ModuleType("tethys_native_install")
    sys.modules[mod.__name__]=mod
    try:
        exec(compile(code,"tethys_search.py","exec"),mod.__dict__)
        mod.CONFIG_DIR=path
        exec(compile(smoke_code,"tethys_smoke.py","exec"),mod.__dict__)
        return asyncio.run(mod.native_smoke())
    finally:
        sys.modules.pop(mod.__name__,None)

def install(values,code,smoke_code,report):
    need(DATA.is_dir() and not DATA.is_symlink() and Path(os.environ.get("DATA_DIR",str(DATA))).resolve()==DATA.resolve(),"unexpected_data_dir")
    target=DATA/"tethys-search"
    if target.exists() or target.is_symlink():
        need(same_config(target,values),"existing_config_requires_review")
        report["already_configured"]=True
        report["smoke"]=run_smoke(code,smoke_code,target)
        need(report["smoke"]["status"].startswith("owui_client_ready"),"container_smoke_failed")
        return
    stage=Path(tempfile.mkdtemp(prefix=".tethys-search-",dir=DATA))
    try:
        for name,value in values.items():
            write(stage/name,value)
        report["smoke"]=run_smoke(code,smoke_code,stage)
        need(report["smoke"]["status"].startswith("owui_client_ready"),"container_smoke_failed")
        need(not target.exists() and not target.is_symlink(),"config_destination_changed")
        os.rename(stage,target)
        report["configured"]=True
    finally:
        if stage.exists():
            shutil.rmtree(stage)

def main():
    report={"checkpoint":"C008OW","stage":"container","status":"owui_setup_failed"}
    try:
        os.umask(0o077)
        try:
            report["owui_version"]=importlib.metadata.version("open-webui")
        except importlib.metadata.PackageNotFoundError:
            report["owui_version"]="unknown"
        values,code,smoke_code=parse(sys.stdin.buffer.read(LIMIT+1))
        report["tool_sha256"]=hashlib.sha256(code.encode()).hexdigest()
        install(values,code,smoke_code,report)
        report["status"]=report["smoke"]["status"]
        report["tool_import"]="pending"
    except Exception as exc:
        report["error_type"]=type(exc).__name__
        report["error"]=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)) else "container_setup_failed"
    print(json.dumps(report,separators=(",",":")),flush=True)
    return 0 if report["status"].startswith("owui_client_ready") else 1

if __name__=="__main__":
    sys.exit(main())

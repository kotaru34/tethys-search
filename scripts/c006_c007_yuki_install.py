#!/usr/bin/env python3
"""One-shot AI-host installer; input is the protected workstation SSH pipe.
No new services, package installs or registry mutation. Stage and smoke
under the existing toolkit identity, then publish only on success.
"""
import base64
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import subprocess as sp
import sys
import tempfile

CODE_NAMES={"search.py","SKILL.md","registration.json","schema.json","src/tethys_evidence/gateway_wire.py"}|{
    "src/tethys_remote/"+n for n in ("__init__.py","client.py","quality.py","profile_catalog.py","search_web.py","harness.py","toolkit.py")}
CREDENTIALS={"ca.pem":65536,"model.secret":128,"consent.secret":128}
MAX_BUNDLE=524288

def require(ok,code):
    if not ok:
        raise ValueError(code)

def unique(items):
    result={}
    for k,v in items:
        require(k not in result,"duplicate_key")
        result[k]=v
    return result

def decode(raw):
    return json.loads(raw,object_pairs_hook=unique)

def bytes_map(row,limits):
    require(isinstance(row,dict) and set(row)==set(limits),"bundle_inventory")
    out={}
    for name,value in row.items():
        limit=limits[name]
        require(isinstance(value,str) and len(value)<=4*((limit+2)//3),"bundle_file_size")
        data=base64.b64decode(value,validate=True)
        require(1<=len(data)<=limit,"bundle_file_size")
        out[name]=data
    return out

def private(value):
    ip=ipaddress.IPv4Address(value)
    require(any(ip in ipaddress.IPv4Network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")),"endpoint")
    return str(ip)

def parse(raw):
    require(1<=len(raw)<=MAX_BUNDLE,"bundle_budget")
    row=decode(raw)
    require(isinstance(row,dict) and set(row)=={"revision","toolkit_user","export","code"},"bundle_schema")
    require(isinstance(row["revision"],str) and re.fullmatch(r"[a-f0-9]{40}",row["revision"]) is not None,"revision_format")
    require(isinstance(row["toolkit_user"],str) and re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}",row["toolkit_user"]) is not None,"toolkit_user_format")
    exp=row["export"]
    require(isinstance(exp,dict) and set(exp)=={"host","source","files"},"export_schema")
    host,source=private(exp["host"]),private(exp["source"])
    require(host!=source,"endpoint")
    creds=bytes_map(exp["files"],CREDENTIALS)
    for k in ("model.secret","consent.secret"):
        require(re.fullmatch(rb"[A-Za-z0-9_-]{32,128}",creds[k].strip()) is not None,"credential_format")
    require(creds["model.secret"].strip()!=creds["consent.secret"].strip(),"credential_format")
    code=bytes_map(row["code"],dict.fromkeys(CODE_NAMES,65536))
    schema=decode(code["schema.json"])
    require(schema["function"]["name"]=="search_web","tool_schema")
    return row["revision"],row["toolkit_user"],host,source,creds,code

def route(host,source):
    p=sp.run(["/usr/sbin/ip","-j","route","get",host],capture_output=True,timeout=10)
    require(p.returncode==0,"ai_route_lookup")
    rows=decode(p.stdout)
    require(isinstance(rows,list) and len(rows)==1 and rows[0].get("prefsrc")==source,"ai_source_mismatch")

def directory(path,uid,gid,create=False):
    if not path.exists() and not path.is_symlink() and create:
        path.mkdir(mode=0o700)
        os.chown(path,uid,gid)
    require(path.is_dir() and not path.is_symlink(),"toolkit_directory")

def write(path,data,mode,uid,gid):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"wb") as f:
        os.fchown(f.fileno(),uid,gid)
        os.fchmod(f.fileno(),mode)
        f.write(data)

def registry_summary(path):
    # Only common structural keys, no registry values, other tools or prompts.
    require(path.is_file() and not path.is_symlink() and path.stat().st_size<=65536,"registry_file")
    r=decode(path.read_bytes())
    container=r.get("tools") if isinstance(r,dict) and "tools" in r else r
    entries=list(container.values()) if isinstance(container,dict) else container if isinstance(container,list) else []
    known={"name","id","title","description","skill","schema","entrypoint","path","command","type","enabled","version","script","manifest"}
    keys=sorted({k for x in entries if isinstance(x,dict) for k in x if k in known})
    has_search=(isinstance(container,dict) and "search_web" in container) or any(
        isinstance(x,dict) and (x.get("name")=="search_web" or x.get("id")=="search_web") for x in entries)
    return {"root_type":type(r).__name__,"tools_container":type(container).__name__,
            "nested_tools":isinstance(r,dict) and "tools" in r,"entry_count":len(entries),
            "recognized_entry_keys":keys,"search_web_present":bool(has_search),"changed":False}

def digest(code):
    return {k:hashlib.sha256(v).hexdigest() for k,v in sorted(code.items())}

def smoke(user,tool,conf):
    p=sp.run(["/usr/sbin/runuser","-u",user,"--","/usr/bin/python3","-B",str(tool/"search.py"),
              "--config",str(conf/"config.json"),"--smoke"],capture_output=True,timeout=630)
    require(len(p.stdout)<=65536,"smoke_receipt")
    try:
        result=decode(p.stdout)
    except (ValueError,TypeError):
        return {"status":"ai_client_smoke_failed","error":"client_no_json"}
    require(isinstance(result,dict) and isinstance(result.get("status"),str),"smoke_receipt")
    if p.returncode:
        result["status"]="ai_client_smoke_failed"
    return result

def install(rev,user,host,source,creds,code,report):
    route(host,source)
    report["route_source_matches"]=True
    try:
        account=pwd.getpwnam(user)
    except KeyError:
        raise ValueError("toolkit_account_not_found") from None
    require(account.pw_uid!=0,"toolkit_user_required")
    uid,gid=account.pw_uid,account.pw_gid
    home=Path(account.pw_dir)
    directory(home,uid,gid)
    toolkit=home/"tethys-toolkit"
    directory(toolkit,uid,gid)
    require((toolkit/"AGENTS.md").is_file(),"existing_toolkit_required")
    report["registry"]=registry_summary(toolkit/"registry.json")
    config_parent=home/".config"
    directory(config_parent,uid,gid,True)
    config_parent=config_parent/"tethys-search"
    directory(config_parent,uid,gid,True)
    target=toolkit/"search"
    conf=config_parent/"q10-client"
    mark={"revision":rev,"sha256":digest(code)}
    if target.exists() or target.is_symlink() or conf.exists() or conf.is_symlink():
        directory(target,uid,gid)
        directory(conf,uid,gid)
        marker=target/"installed.json"
        require(marker.is_file() and not marker.is_symlink() and marker.stat().st_size<=65536 and decode(marker.read_bytes())==mark,"existing_tool_requires_review")
        for name,expected in mark["sha256"].items():
            f=target/name
            require(f.is_file() and not f.is_symlink() and f.stat().st_size<=65536 and hashlib.sha256(f.read_bytes()).hexdigest()==expected,"existing_tool_drift")
        # No credential replacement. Existing installation can be re-smoked.
        result=smoke(user,target,conf)
        report["smoke"]=result
        report["already_installed"]=True
        require(result.get("status","").startswith("ai_client_ready"),"ai_client_smoke_failed")
        return result["status"]
    stage=Path(tempfile.mkdtemp(prefix=".search-stage-",dir=toolkit))
    cstage=None
    config_published=False
    try:
        stage.chmod(0o755)
        for name,data in code.items():
            dest=stage/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            for parent in dest.parents:
                if parent==stage:
                    break
                parent.chmod(0o755)
            write(dest,data,0o755 if name=="search.py" else 0o644,0,0)
        write(stage/"installed.json",(json.dumps(mark,sort_keys=True)+"\n").encode(),0o644,0,0)
        cstage=Path(tempfile.mkdtemp(prefix=".q10-stage-",dir=config_parent))
        os.chown(cstage,uid,gid)
        for name,data in creds.items():
            write(cstage/name,data,0o600,uid,gid)
        config={"host":host,"ca":"ca.pem","model_secret":"model.secret","consent_secret":"consent.secret"}
        write(cstage/"config.json",(json.dumps(config,separators=(",",":"))+"\n").encode(),0o600,uid,gid)
        result=smoke(user,stage,cstage)
        report["smoke"]=result
        require(result.get("status","").startswith("ai_client_ready"),"ai_client_smoke_failed")
        require(not target.exists() and not target.is_symlink() and not conf.exists() and not conf.is_symlink(),"destination_changed")
        os.rename(cstage,conf)
        config_published=True
        os.rename(stage,target)
        report["installed"]=True
        return result["status"]
    except Exception:
        if config_published and not target.exists() and not target.is_symlink():
            os.rename(conf,cstage)
        raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
        if cstage is not None and cstage.exists():
            shutil.rmtree(cstage)

def main():
    report={"checkpoint":"C008Y","status":"ai_toolkit_setup_failed"}
    try:
        require(os.geteuid()==0,"root_required")
        os.umask(0o077)
        revision,user,host,source,creds,code=parse(sys.stdin.buffer.read(MAX_BUNDLE+1))
        report["revision"]=revision
        status=install(revision,user,host,source,creds,code,report)
        report["status"]="ai_toolkit_ready" if status=="ai_client_ready" else "ai_toolkit_ready_media_review"
        report["native_harness_registration"]="pending"
    except (OSError,ValueError,TypeError,KeyError,sp.TimeoutExpired) as exc:
        report["error_type"]=type(exc).__name__
        report["error"]=str(exc) if isinstance(exc,ValueError) and re.fullmatch(r"[a-z][a-z0-9_]{2,80}",str(exc)) else "install_failed_no_raw_output"
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"].startswith("ai_toolkit_ready") else 1

if __name__=="__main__":
    sys.exit(main())

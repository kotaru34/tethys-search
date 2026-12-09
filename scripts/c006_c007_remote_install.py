#!/usr/bin/env python3
"""Root-only activation of the C008 remote layer; no new TCP listener."""
import argparse
import base64
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import pwd
import re
import secrets
import ssl
import stat
import subprocess as sp
import sys
import tempfile
import time

import c006_c007_remote_inspect as inspect

ROOT=inspect.ROOT
BASE=inspect.BASE
STATE=inspect.STATE
NGINX=STATE/"nginx.conf"
SERVICE=inspect.SERVICE
AUTH=Path("/etc/tethys-c008-remote")
RUN=Path("/run/tethys-c008-remote")
UNIT_DIR=Path("/etc/systemd/system")
MANIFEST=AUTH/"installed.json"
BACKUP=AUTH/"nginx.before"
LOCK=Path("/run/tethys-c008-remote-install.lock")
BASELINE_SHA="baa7879b12b528a6ac866279f02beded8e40fc848cce3e4d946d7d019cdd0755"
CANDIDATE_SHA="59300e7f24e916d9700aaff88042616df846c0b41df9f229fe79ed40fd00e5c1"
ROLES=("model","consent")
SOCKETS=[f"tethys-c008-remote-{r}.socket" for r in ROLES]
SERVICES=[f"tethys-c008-remote-{r}.service" for r in ROLES]
UNITS=SOCKETS+SERVICES
ENV=inspect.ENV

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def command(*args,data=None,timeout=45):
    p=sp.run(args,input=data,stdout=sp.PIPE,stderr=sp.PIPE,env=ENV,cwd="/",timeout=timeout)
    require(p.returncode==0,"command_failed_"+Path(args[0]).name)
    return p.stdout

def system(*args):
    return command("/usr/bin/systemctl",*args)

def prop(unit,key):
    return system("show",unit,"--property="+key,"--value").decode().strip()

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(row):
    return (json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode()

def create(path,data,mode=0o600,gid=0):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"wb") as f:
        os.fchown(f.fileno(),0,gid)
        os.fchmod(f.fileno(),mode)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())

def atomic(path,data,mode,gid):
    fd,tmp=tempfile.mkstemp(prefix=".c008-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchown(f.fileno(),0,gid)
            os.fchmod(f.fileno(),mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)

def tcp_snapshot():
    lines=command("/usr/bin/ss","-H","-ltn").decode().splitlines()
    return sorted(x.split()[3] for x in lines if len(x.split())>=5)

def firewall_snapshot():
    return command("/usr/sbin/nft","-s","list","table","inet","tethys_c003")

def c005():
    result=json.loads(command("/usr/bin/python3","-B",str(BASE/"scripts/c005.py"),"verify"))
    return result.get("status")=="local_fetch_ready_external_gates_pending"

def trusted_checkout(revision):
    require(os.geteuid()==0 and Path(__file__).resolve()==ROOT/"scripts/c006_c007_remote_install.py","operator_checkout_required")
    require(inspect.check_repo(ROOT,revision)==revision,"revision_mismatch")
    for p in (Path("/opt"),ROOT/"deploy",ROOT/"deploy/c008-remote",Path("/etc"),UNIT_DIR,STATE):
        inspect.trusted(p,True)
    # No symlink or writable module in either bridge's import tree.
    for directory,dirs,files in os.walk(ROOT/"src",followlinks=False):
        inspect.trusted(Path(directory),True)
        for d in dirs:
            inspect.trusted(Path(directory)/d,True)
        for f in files:
            inspect.trusted(Path(directory)/f)
    require(inspect.check_repo(BASE,inspect.BASE_REV)==inspect.BASE_REV,"c005_revision")
    require(inspect.check_repo(inspect.LOCAL,inspect.LOCAL_REV)==inspect.LOCAL_REV,"local_revision")
    require(not os.path.lexists("/run/tethys-c008-backend-fault"),"operator_review_required")
    require(c005(),"c005_before")
    require(prop("tethys-c008-gateway.socket","ActiveState")=="active" and prop("tethys-c008-backend.socket","ActiveState")=="active","local_sockets_inactive")

def baseline():
    conf=inspect.module("accepted_c003_config",BASE/"scripts/c003_config.py")
    p=json.loads(inspect.read(STATE/"operator.json",8192))
    values=conf.inputs(p["bind"],p["edge"],p["family"],p["ai_source"])
    expected=conf.nginx_config(*values).encode()
    sys.path.insert(0,str(ROOT/"src"))
    from tethys_remote.ingress import extend_config
    candidate=extend_config(expected.decode(),expected.decode(),values[0]).encode()
    require(sha(expected)==BASELINE_SHA and sha(candidate)==CANDIDATE_SHA,"reviewed_config_hash_mismatch")
    return values,expected,candidate

def reload_nginx():
    require(prop(SERVICE,"ActiveState")=="active","ingress_inactive")
    pid=prop(SERVICE,"MainPID")
    require(pid.isdecimal() and int(pid)>1,"ingress_master_missing")
    command("/usr/sbin/nginx","-t","-c",str(NGINX))
    # HUP only the dedicated master; do not restart ingress or core.
    system("kill","--kill-whom=main","--signal=HUP",SERVICE)
    require(prop(SERVICE,"MainPID")==pid,"ingress_master_changed")

def auth_pair(role):
    password=secrets.token_urlsafe(40)
    username="c008-"+role
    line=command("/usr/bin/htpasswd","-n","-i","-B","-C","10",username,data=(password+"\n").encode()).strip()
    require(re.fullmatch(re.escape(username.encode())+rb":\$2[aby]\$10\$[./A-Za-z0-9]{53}",line) is not None,"bcrypt_output")
    return password,line+b"\n"

def credentials():
    out={}
    for role in ROLES:
        p=AUTH/(role+".secret")
        st=inspect.trusted(p)
        require(stat.S_IMODE(st.st_mode)==0o600 and st.st_gid==0 and 1<=st.st_size<=128,"credential_permissions")
        out[role]=p.read_text().strip()
    return out

def tls_probe(values,passwords,*,checks=None,probes=None):
    ip,_,family,_=values
    ctx=ssl.create_default_context(cafile=str(STATE/"ca.pem"))
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    checks={} if checks is None else checks
    probes={} if probes is None else probes
    last=0.0
    user="remote_probe_"+secrets.token_hex(8)
    query={"operation":"search","profile":"standard","category":"standard","query":"FreeBSD documentation","max_results":3}
    row={"action":"execute","user":user,"chat":"fixture","request":query}
    def call(path,role=None,body=row,method="POST",port=18444,host=ip):
        nonlocal last
        # The existing 12/min AI budget remains unchanged.
        delay=5.1-(time.monotonic()-last)
        if delay>0:
            time.sleep(delay)
        last=time.monotonic()
        headers={"Host":host,"Content-Type":"application/json","Connection":"close"}
        if role:
            headers["Authorization"]="Basic "+base64.b64encode(("c008-"+role+":"+passwords[role]).encode()).decode()
        conn=http.client.HTTPSConnection(ip,port,timeout=385,context=ctx,source_address=("127.0.0.1",0))
        start=time.monotonic()
        try:
            conn.request(method,path,body=canonical(body) if method=="POST" else None,headers=headers)
            res=conn.getresponse()
            raw=res.read(256*1024+1)
            require(len(raw)<=256*1024,"probe_reply_budget")
            result=json.loads(raw) if res.status==200 else {}
            return res.status,result,round((time.monotonic()-start)*1000)
        finally:
            conn.close()
    # Reload is asynchronous. A bounded readiness check uses no credential
    # or payload; never retries a tool execution.
    for _ in range(20):
        status,_,_=call("/v1/tool")
        if status==401:
            break
    else:
        raise RuntimeError("reload_not_ready")
    checks["unauthenticated_denied"]=True
    checks["model_not_consent"]=call("/v1/consent","model")[0]==401
    checks["consent_not_model"]=call("/v1/tool","consent")[0]==401
    checks["legacy_search_preserved"]=call("/search?format=json&q=fixture",method="GET")[0]==401
    checks["model_not_legacy"]=call("/search?format=json&q=fixture","model",method="GET")[0]==401
    checks["family_auth_preserved"]=call("/",method="GET",port=18443,host=family)[0]==401
    checks["model_action_denied"]=call("/v1/tool","model",row|{"action":"attachment_grant"})[0]==403
    checks["consent_action_denied"]=call("/v1/consent","consent")[0]==403
    code,r,ms=call("/v1/tool","model",row|{"request":query|{"profile":"private"}})
    checks["private_denied"]=code==200 and r.get("status")=="blocked"
    code,r,ms=call("/v1/tool","model",row|{"request":query|{"profile":"tor"}})
    checks["tor_denied"]=code==200 and r.get("status")=="blocked"
    # Real PDF roundtrip, no actual image upload.
    from c006_c007_smoke import pdf_fixture
    add={"action":"attachment_add","user":user,"chat":"fixture","request":{"profile":"standard","mime":"application/pdf","data_b64":base64.b64encode(pdf_fixture()).decode()}}
    code,r,_=call("/v1/consent","consent",add)
    require(code==200 and r.get("status")=="ok" and isinstance(r.get("attachment_id"),str),"pdf_attachment_add")
    aid=r["attachment_id"]
    pdf=row|{"request":{"operation":"pdf","profile":"standard","attachment_id":aid}}
    try:
        code,r,_=call("/v1/tool","model",pdf|{"chat":"other"})
        checks["pdf_cross_chat_denied"]=code==200 and r.get("status")=="invalid_request"
        code,r,ms=call("/v1/tool","model",pdf)
        checks["pdf_roundtrip"]=code==200 and r.get("status")=="ok" and r.get("page_count")==1
        probes["pdf"]={"status":r.get("status"),"page_count":r.get("page_count"),"elapsed_ms":ms}
    finally:
        code,r,_=call("/v1/consent","consent",add|{"action":"attachment_remove","request":{"profile":"standard","attachment_id":aid}})
        checks["pdf_removed"]=code==200 and r.get("status")=="ok"
    code,r,ms=call("/v1/tool","model",row|{"user":user+"_search"})
    checks["search_transport"]=code==200 and r.get("status") in ("ok","partial","no_results","unavailable","insufficient")
    probes["search"]={"status":r.get("status"),"results":len(r.get("results",[])),"elapsed_ms":ms}
    return checks,probes

def services_ok():
    worker=pwd.getpwnam("www-data")
    for role in ROLES:
        sock=RUN/(role+".sock")
        st=sock.lstat()
        if not (stat.S_ISSOCK(st.st_mode) and st.st_uid==0 and st.st_gid==worker.pw_gid and stat.S_IMODE(st.st_mode)==0o660):
            return False
        unit=f"tethys-c008-remote-{role}.service"
        pid=int(prop(unit,"MainPID"))
        if pid<=1 or prop(unit,"ActiveState")!="active":
            return False
        status=dict(x.split(":",1) for x in Path(f"/proc/{pid}/status").read_text().splitlines() if ":" in x)
        uid=pwd.getpwnam("tethys-c008-"+role).pw_uid
        if set(map(int,status["Uid"].split()))!={uid} or int(status["CapEff"].strip(),16)!=0 or status["NoNewPrivs"].strip()!="1":
            return False
        if os.readlink(f"/proc/{pid}/ns/net")==os.readlink("/proc/1/ns/net"):
            return False
    return True

def load_install(revision,expected,candidate):
    inspect.trusted(AUTH,True)
    m=json.loads(inspect.read(MANIFEST,8192))
    require(m.get("revision")==revision and m.get("baseline")==sha(expected) and m.get("candidate")==sha(candidate),"manifest_mismatch")
    require(inspect.read(BACKUP,65536)==expected and inspect.read(NGINX,65536)==candidate,"config_drift")
    require(set(m["units"])==set(UNITS),"manifest_mismatch")
    for name in UNITS:
        require(sha(inspect.read(UNIT_DIR/name,65536))==m["units"][name],"unit_drift")
    for role in ROLES:
        require(sha(inspect.read(AUTH/(role+".htpasswd"),4096))==m["hashes"][role],"credential_hash_drift")
    return m

def rollback_probe(values):
    ip=values[0]
    ctx=ssl.create_default_context(cafile=str(STATE/"ca.pem"))
    # New connections must see the old default 404, not new auth/routes.
    # This proves the live nginx workers actually reloaded the old config.
    for _ in range(20):
        conn=http.client.HTTPSConnection(ip,18444,timeout=3,context=ctx,source_address=("127.0.0.1",0))
        try:
            conn.request("POST","/v1/tool",body=b"{}",headers={"Content-Type":"application/json","Connection":"close"})
            res=conn.getresponse()
            res.read(4096)
            if res.status==404:
                return
        except (OSError,http.client.HTTPException):
            pass
        finally:
            conn.close()
        time.sleep(.5)
    raise RuntimeError("rollback_reload_unconfirmed")

def restore(expected,candidate,mode,gid,values):
    current=inspect.read(NGINX,65536)
    require(current in (expected,candidate),"config_drift")
    if current==candidate:
        atomic(NGINX,expected,mode,gid)
        reload_nginx()
    require(inspect.read(NGINX,65536)==expected,"rollback_config")
    rollback_probe(values)

def stop_bridges():
    system("stop",*SOCKETS)
    system("stop",*SERVICES)
    system("disable",*SOCKETS)

def apply(revision,values,expected,candidate):
    r=json.loads(command("/usr/bin/python3","-B",str(ROOT/"scripts/c006_c007_remote_inspect.py")))
    require(r.get("status")=="remote_preflight_ready" and r.get("baseline_sha256")==BASELINE_SHA and r.get("candidate_sha256")==CANDIDATE_SHA,"remote_preflight_failed")
    for name in UNITS:
        require(not os.path.lexists(UNIT_DIR/name) and prop(name,"LoadState")=="not-found","unit_collision")
    st=inspect.trusted(NGINX)
    mode=stat.S_IMODE(st.st_mode)
    gid=st.st_gid
    tcp=tcp_snapshot()
    fw=firewall_snapshot()
    worker=pwd.getpwnam("www-data")
    data={name:inspect.read(ROOT/"deploy/c008-remote"/name,65536) for name in UNITS}
    created=[]
    started=False
    changed=False
    AUTH.mkdir(mode=0o700)
    try:
        os.chown(AUTH,0,worker.pw_gid)
        AUTH.chmod(0o750)
        create(BACKUP,expected)
        created.append(BACKUP)
        hashes={}
        for role in ROLES:
            password,line=auth_pair(role)
            p=AUTH/(role+".secret")
            create(p,(password+"\n").encode())
            created.append(p)
            p=AUTH/(role+".htpasswd")
            create(p,line,0o640,worker.pw_gid)
            created.append(p)
            hashes[role]=sha(line)
        for name,body in data.items():
            p=UNIT_DIR/name
            create(p,body,0o644)
            created.append(p)
        m={"revision":revision,"baseline":sha(expected),"candidate":sha(candidate),"mode":mode,"gid":gid,
           "units":{k:sha(v) for k,v in data.items()},"hashes":hashes}
        create(MANIFEST,canonical(m))
        created.append(MANIFEST)
        command("/usr/bin/systemd-analyze","verify",*[str(UNIT_DIR/n) for n in UNITS])
        # Verify the full rendered config before replacing the live file.
        tmp=AUTH/"nginx.candidate"
        create(tmp,candidate)
        created.append(tmp)
        command("/usr/sbin/nginx","-t","-c",str(tmp))
        system("daemon-reload")
        started=True
        system("start",*SOCKETS)
        require(inspect.read(NGINX,65536)==expected,"config_drift")
        changed=True # rollback also covers a failure after atomic replacement
        atomic(NGINX,candidate,mode,gid)
        reload_nginx()
        checks,probes=tls_probe(values,credentials())
        checks["bridge_isolation"]=services_ok()
        checks["tcp_listeners_unchanged"]=tcp==tcp_snapshot()
        checks["c003_firewall_unchanged"]=fw==firewall_snapshot()
        checks["c005_after"]=c005()
        checks["no_backend_fault"]=not os.path.lexists("/run/tethys-c008-backend-fault")
        if not all(checks.values()):
            raise AcceptanceError(checks,probes)
        system("enable",*SOCKETS)
        tmp.unlink()
        return {"status":"remote_ingress_local_ready_ai_host_pending","checks":checks,"probes":probes}
    except Exception:
        # Keep state if rollback cannot be proved; no automatic removal of
        # credentials/config in an uncertain live nginx state.
        if changed:
            restore(expected,candidate,mode,gid,values)
        if started:
            stop_bridges()
        for p in reversed(created):
            if os.path.lexists(p):
                p.unlink()
        AUTH.rmdir()
        system("daemon-reload")
        require(c005(),"c005_after_rollback")
        raise

class AcceptanceError(RuntimeError):
    def __init__(self,checks,probes):
        super().__init__("remote_acceptance_failed")
        self.checks=checks
        self.probes=probes

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("apply","verify","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008-remote-ingress","action":args.action,"revision":args.revision}
    try:
        os.umask(0o077)
        require(os.geteuid()==0,"root_required")
        fd=os.open(LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,"rb") as lock:
            require(os.fstat(lock.fileno()).st_uid==0 and stat.S_ISREG(os.fstat(lock.fileno()).st_mode),"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            trusted_checkout(args.revision)
            values,expected,candidate=baseline()
            if args.action=="apply":
                report.update(apply(args.revision,values,expected,candidate))
            else:
                m=load_install(args.revision,expected,candidate)
                if args.action=="verify":
                    checks,probes=tls_probe(values,credentials())
                    checks["bridge_isolation"]=services_ok()
                    checks["c005_after"]=c005()
                    checks["no_backend_fault"]=not os.path.lexists("/run/tethys-c008-backend-fault")
                    report.update(status="remote_ingress_local_ready_ai_host_pending" if all(checks.values()) else "remote_verify_failed",checks=checks,probes=probes)
                else:
                    restore(expected,candidate,m["mode"],m["gid"],values)
                    stop_bridges()
                    for name in UNITS:
                        (UNIT_DIR/name).unlink()
                    system("daemon-reload")
                    require(c005(),"c005_after")
                    # Retain protected credentials and backup for review;
                    # do not reapply blindly over a prior installation.
                    report.update(status="remote_ingress_removed_state_retained")
    except Exception as exc:
        if isinstance(exc,AcceptanceError):
            report.update(checks=exc.checks,probes=exc.probes)
        safe={"root_required","operator_checkout_required","revision_mismatch","reviewed_config_hash_mismatch","remote_preflight_failed","unit_collision","config_drift","manifest_mismatch","unit_drift","credential_hash_drift","remote_acceptance_failed","operator_review_required","c005_before","c005_after","c005_after_rollback","reload_not_ready","pdf_attachment_add","ingress_inactive","ingress_master_changed","ingress_master_missing","rollback_reload_unconfirmed","local_sockets_inactive"}
        code=str(exc)
        report.update(status="remote_install_or_review_failed",error=code if code in safe or code.startswith("command_failed_") else "remote_operation_failed",error_type=type(exc).__name__,state_retained=AUTH.exists())
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"] in ("remote_ingress_local_ready_ai_host_pending","remote_ingress_removed_state_retained") else 1

if __name__=="__main__":
    sys.exit(main())

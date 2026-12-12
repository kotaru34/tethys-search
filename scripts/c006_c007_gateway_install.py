#!/usr/bin/env python3
"""Root-only local gateway installation. No remote ingress or C005 edits."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import grp
import secrets
import stat
import subprocess as sp
import sys
import time

ROOT=Path("/opt/tethys-search-evidence")
CONF=Path("/etc/tethys-c008")
CONFIG=CONF/"local.json"
MANIFEST=CONF/"installed.json"
UNIT_DIR=Path("/etc/systemd/system")
SOCKET_DIR=Path("/run/tethys-c008")
FAULT=Path("/run/tethys-c008-backend-fault")
GATEWAY="tethys-c008-gateway"
BACKEND="tethys-c008-backend"
MODEL="tethys-c008-model"
CONSENT="tethys-c008-consent"
CLIENTS="tethys-c008-clients"
SOCKETS=[BACKEND+".socket",GATEWAY+".socket"]
SERVICES=[GATEWAY+".service",BACKEND+".service"]
UNITS=SOCKETS+SERVICES
ENV={"PATH":"/usr/sbin:/usr/bin:/sbin:/bin","LANG":"C.UTF-8","HOME":"/root","PYTHONDONTWRITEBYTECODE":"1"}
CLIENT_CODE="""import json,sys
sys.path.insert(0,"/opt/tethys-search-evidence/src")
from tethys_evidence.gateway_local import LocalClient
from tethys_evidence.gateway_wire import exchange
p=json.load(sys.stdin)
try:
    if p["kind"]=="backend":
        r=exchange("/run/tethys-c008/backend.sock",{},expected_uid=0,wait=3)
    else:
        r=LocalClient("/run/tethys-c008/gateway.sock").request(p["user"],p["chat"],p["action"],p["request"])
except PermissionError:
    r={"status":"blocked","error":"socket_permissions"}
except (OSError,ValueError):
    r={"status":"unavailable","error":"transport_failed"}
print(json.dumps(r,ensure_ascii=True,allow_nan=False))
"""

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def command(*args,timeout=30,data=None,check=True):
    p=sp.run(args,input=data,stdout=sp.PIPE,stderr=sp.PIPE,env=ENV,cwd="/",timeout=timeout)
    if check:
        require(p.returncode==0,"command_failed_"+Path(args[0]).name)
    return p

def system(*args,**kw):
    return command("/usr/bin/systemctl",*args,**kw)

def prop(unit,name):
    return system("show",unit,"--property="+name,"--value").stdout.decode().strip()

def trusted(path,directory=False):
    st=path.lstat()
    require(st.st_uid==0 and not st.st_mode&0o022 and
            (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)),"untrusted_path")
    return st

def digest(data):
    return hashlib.sha256(data).hexdigest()

def canonical(row):
    return (json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode()

def create(path,data,mode):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"wb") as f:
        os.fchmod(f.fileno(),mode)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())

def tcp_snapshot():
    lines=command("/usr/bin/ss","-H","-ltn").stdout.decode().splitlines()
    return sorted(line.split()[3] for line in lines if len(line.split())>=5)

def verify_c005():
    from c006_c007_gateway_fixture import verify_c005 as verify
    return verify()

def preflight(revision):
    require(os.geteuid()==0 and Path(__file__).resolve()==ROOT/"scripts/c006_c007_gateway_install.py","operator_checkout_required")
    require(len(revision)==40 and all(c in "0123456789abcdef" for c in revision),"revision_required")
    for p in (Path("/opt"),ROOT,ROOT/"src",ROOT/"scripts",ROOT/"deploy",ROOT/"deploy/c008",Path("/etc"),UNIT_DIR):
        trusted(p,True)
    # Verify both packages loaded by the root and unprivileged services.
    for name in ("tethys_search","tethys_evidence"):
        for directory,dirs,files in os.walk(ROOT/"src"/name,followlinks=False):
            trusted(Path(directory),True)
            for d in dirs:
                trusted(Path(directory)/d,True)
            for f in files:
                trusted(Path(directory)/f)
    import c006_c007 as operator
    operator.preflight()
    require(operator.git(ROOT,"rev-parse","HEAD")==revision,"revision_mismatch")
    require(not os.path.lexists(FAULT),"operator_review_required")
    require(verify_c005(),"c005_before")
    return operator

def absent(name,lookup):
    try:
        lookup(name)
    except KeyError:
        return True
    return False

def identities():
    rows={name:pwd.getpwnam(name) for name in (GATEWAY,MODEL,CONSENT)}
    g=grp.getgrnam(GATEWAY).gr_gid
    clients=grp.getgrnam(CLIENTS).gr_gid
    require(len({x.pw_uid for x in rows.values()})==3 and all(x.pw_uid>0 for x in rows.values()),"identity_uid")
    for name,p in rows.items():
        expected=g if name==GATEWAY else clients
        require(p.pw_gid==expected and p.pw_shell=="/usr/sbin/nologin" and p.pw_dir=="/nonexistent"
                and set(os.getgrouplist(name,p.pw_gid))=={expected},"identity_scope")
    return {"gateway_uid":rows[GATEWAY].pw_uid,"model_uid":rows[MODEL].pw_uid,"consent_uid":rows[CONSENT].pw_uid}

def create_identities():
    for name in (GATEWAY,MODEL,CONSENT):
        require(absent(name,pwd.getpwnam),"identity_collision")
    for name in (GATEWAY,CLIENTS):
        require(absent(name,grp.getgrnam),"group_collision")
    for name in (GATEWAY,CLIENTS):
        command("/usr/sbin/groupadd","--system",name)
    for name in (GATEWAY,MODEL,CONSENT):
        command("/usr/sbin/useradd","--system","--no-create-home","--home-dir","/nonexistent",
                "--shell","/usr/sbin/nologin","--gid",GATEWAY if name==GATEWAY else CLIENTS,name)
    return identities()

def client(name,action,request,user,chat="fixture",kind="gateway"):
    row={"kind":kind,"action":action,"request":request,"user":user,"chat":chat}
    p=command("/usr/sbin/runuser","-u",name,"--","/usr/bin/python3","-I","-B","-c",CLIENT_CODE,
              data=canonical(row),timeout=380)
    require(1<=len(p.stdout)<=256*1024,"client_response_budget")
    result=json.loads(p.stdout)
    require(isinstance(result,dict) and isinstance(result.get("status"),str),"client_response")
    return result

def socket_check(path,group):
    st=path.lstat()
    return stat.S_ISSOCK(st.st_mode) and st.st_uid==0 and st.st_gid==grp.getgrnam(group).gr_gid and stat.S_IMODE(st.st_mode)==0o660

def service_check(cfg):
    gateway_pid=int(prop(GATEWAY+".service","MainPID"))
    backend_pid=int(prop(BACKEND+".service","MainPID"))
    if not gateway_pid or not backend_pid:
        return False
    def status(pid):
        return dict(line.split(":",1) for line in Path("/proc",str(pid),"status").read_text().splitlines() if ":" in line)
    g=status(gateway_pid)
    b=status(backend_pid)
    return (set(map(int,g["Uid"].split()))=={cfg["gateway_uid"]} and int(g["CapEff"].strip(),16)==0
            and g["NoNewPrivs"].strip()=="1" and set(map(int,b["Uid"].split()))=={0}
            and os.readlink("/proc/%d/ns/net"%gateway_pid)!=os.readlink("/proc/1/ns/net"))

def probe(cfg,*,checks=None,probes=None):
    checks={} if checks is None else checks
    probes={} if probes is None else probes
    user="c008_"+secrets.token_hex(6)
    def model(row,chat="fixture"):
        return client(MODEL,"execute",row,user,chat)
    def consent(action,row):
        return client(CONSENT,action,row,user)
    query={"operation":"search","profile":"standard","query":"FreeBSD documentation","category":"standard","max_results":3}
    checks["socket_permissions"]=socket_check(SOCKET_DIR/"gateway.sock",CLIENTS) and socket_check(SOCKET_DIR/"backend.sock",GATEWAY)
    checks["model_direct_backend_denied"]=client(MODEL,"execute",{},user,kind="backend").get("error")=="socket_permissions"
    checks["consent_direct_backend_denied"]=client(CONSENT,"execute",{},user,kind="backend").get("error")=="socket_permissions"
    checks["model_cannot_grant"]=client(MODEL,"attachment_grant",{},user)["status"]=="blocked"
    checks["consent_cannot_execute"]=consent("execute",query)["status"]=="blocked"
    checks["private_denied"]=model(query|{"profile":"private"})["status"]=="blocked"
    checks["tor_denied"]=model(query|{"profile":"tor"})["status"]=="blocked"
    # No provider upload: exercise the persistent backend using a generated PDF.
    from c006_c007_smoke import pdf_fixture
    import base64
    a=consent("attachment_add",{"profile":"standard","mime":"application/pdf","data_b64":base64.b64encode(pdf_fixture()).decode("ascii")})
    require(a["status"]=="ok","attachment_add")
    aid=a["attachment_id"]
    row={"operation":"pdf","profile":"standard","attachment_id":aid}
    try:
        checks["pdf_cross_chat_denied"]=model(row,"other")["status"]=="invalid_request"
        result=model(row)
        probes["pdf"]={"status":result["status"],"page_count":result.get("page_count")}
        if "error" in result:
            probes["pdf"]["error"]=result["error"]
        checks["pdf_parsed"]=result["status"]=="ok" and result.get("page_count")==1
    finally:
        checks["pdf_removed"]=consent("attachment_remove",{"profile":"standard","attachment_id":aid})["status"]=="ok"
    probes["services"]={name:{k:prop(name,k) for k in ("ActiveState","SubState","Result","ExecMainStatus","MainPID")} for name in SERVICES}
    checks["service_isolation"]=service_check(cfg)
    checks["no_backend_fault"]=not os.path.lexists(FAULT)
    if not all(checks.values()):
        return checks,probes
    # Fresh fixture identities avoid the six requests/user/minute budget.
    for name,args in (
        ("wiki_lookup_no_fetch",{"operation":"quick_lookup","profile":"standard","query":"FreeBSD","category":"wiki","max_chars":1000,"fetch_top":0}),
        ("wiki_lookup_fetch",{"operation":"quick_lookup","profile":"standard","query":"FreeBSD","category":"wiki","max_chars":1000,"fetch_top":1}),
        ("standard",query),
        ("fetch",{"operation":"fetch","profile":"standard","url":"https://www.rfc-editor.org/rfc/rfc2606.html","max_chars":3000})):
        start=time.monotonic()
        result=client(MODEL,"execute",args,user+"_"+name)
        probes[name]={"status":result["status"],"elapsed_ms":round((time.monotonic()-start)*1000),
                      "results":len(result.get("results",[])),"evidence":len(result.get("evidence",[])),
                      "markdown_chars":len(result.get("markdown",""))}
        for k in ("search_sources","snippet_sources","structured_sources","fetched_documents","unresponsive_engines","error"):
            if k in result:
                probes[name][k]=result[k]
    checks["no_backend_fault"]=not os.path.lexists(FAULT)
    return checks,probes

def load_install(revision):
    trusted(CONF,True)
    require(trusted(MANIFEST).st_size<=8192 and trusted(CONFIG).st_size<=4096,"manifest_budget")
    manifest=json.loads(MANIFEST.read_bytes())
    cfg=json.loads(CONFIG.read_bytes())
    require(isinstance(manifest,dict) and isinstance(cfg,dict) and manifest.get("revision")==revision,"installed_revision")
    expected={"revision":revision,**identities()}
    if "profile_search" in cfg:
        from tethys_quality.profile_search import validate_admission
        expected["profile_search"]=validate_admission(cfg["profile_search"])
    require(cfg==expected,"installed_revision")
    require(set(manifest.get("units",{}))==set(UNITS) and digest(CONFIG.read_bytes())==manifest.get("config_sha256"),"installed_manifest")
    for name in UNITS:
        path=UNIT_DIR/name
        require(trusted(path).st_size<=65536 and digest(path.read_bytes())==manifest["units"][name],"installed_unit_changed")
    return cfg,manifest

def stop_local():
    # No automatic clearing of the in-flight marker, even on failure.
    require(not os.path.lexists(FAULT),"operator_review_required")
    system("stop",GATEWAY+".socket",BACKEND+".socket")
    require(not os.path.lexists(FAULT),"operator_review_required")
    system("stop",*SERVICES)
    system("disable",*SOCKETS)

class AcceptanceError(RuntimeError):
    def __init__(self,checks,probes):
        super().__init__("local_acceptance_failed")
        self.checks=checks
        self.probes=probes

def apply(revision):
    require(not os.path.lexists(CONF) and not os.path.lexists(SOCKET_DIR),"installation_exists")
    for name in UNITS:
        require(not os.path.lexists(UNIT_DIR/name) and prop(name,"LoadState")=="not-found","unit_collision")
    data={}
    for name in UNITS:
        path=ROOT/"deploy/c008"/name
        require(trusted(path).st_size<=65536,"unit_template_budget")
        data[name]=path.read_bytes()
    before=tcp_snapshot()
    cfg={"revision":revision,**create_identities()}
    CONF.mkdir(mode=0o755)
    CONF.chmod(0o755) # service reads nonsecret local.json; umask is 0077
    created=[]
    started=False
    try:
        create(CONFIG,canonical(cfg),0o644)
        created.append(CONFIG)
        for name,body in data.items():
            path=UNIT_DIR/name
            create(path,body,0o644)
            created.append(path)
        manifest={"revision":revision,"units":{k:digest(v) for k,v in data.items()},
                  "config_sha256":digest(canonical(cfg))}
        create(MANIFEST,canonical(manifest),0o600)
        created.append(MANIFEST)
        command("/usr/bin/systemd-analyze","verify",*[str(UNIT_DIR/name) for name in UNITS],timeout=45)
        system("daemon-reload")
        started=True
        system("start",*SOCKETS)
        checks,probes=probe(cfg)
        checks["tcp_listeners_unchanged"]=before==tcp_snapshot()
        checks["c005_after"]=verify_c005()
        if not all(checks.values()):
            raise AcceptanceError(checks,probes)
        system("enable",*SOCKETS)
        return {"status":"local_services_ready_remote_ingress_pending","checks":checks,"probes":probes}
    except Exception:
        # Roll back only our own just-created files, not unrelated services.
        # If cleanup is uncertain, retain everything for manual review.
        if started:
            stop_local()
        for path in reversed(created):
            path.unlink()
        CONF.rmdir()
        system("daemon-reload")
        raise

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("apply","verify","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008-local-services","revision":args.revision,"action":args.action}
    try:
        os.umask(0o077)
        preflight(args.revision)
        if args.action=="apply":
            report.update(apply(args.revision))
        else:
            cfg,_=load_install(args.revision)
            if args.action=="verify":
                checks,probes=probe(cfg)
                checks["c005_after"]=verify_c005()
                report.update(status="local_services_ready_remote_ingress_pending" if all(checks.values()) else "local_verify_failed",checks=checks,probes=probes)
            else:
                stop_local()
                for name in UNITS:
                    (UNIT_DIR/name).unlink()
                MANIFEST.unlink()
                CONFIG.unlink()
                CONF.rmdir()
                system("daemon-reload")
                require(verify_c005(),"c005_after")
                report.update(status="local_services_removed_accounts_retained")
    except Exception as exc:
        # Fixed categories only. No raw command output, payloads or credentials.
        code=str(exc)
        if isinstance(exc,AcceptanceError):
            report.update(checks=exc.checks,probes=exc.probes)
        safe={"operator_checkout_required","revision_required","revision_mismatch","operator_review_required","c005_before","c005_after","identity_collision","group_collision","unit_collision","installation_exists","identity_scope","identity_uid","untrusted_path","local_acceptance_failed","installed_revision","installed_manifest","installed_unit_changed","manifest_budget","unit_template_budget","attachment_add","client_response","client_response_budget"}
        report.update(status="local_install_or_review_failed",error=code if code in safe or code.startswith("command_failed_") else "local_operation_failed",
                      error_type=type(exc).__name__,fault_marker_present=os.path.lexists(FAULT),accounts_may_be_retained=True)
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"] in ("local_services_ready_remote_ingress_pending","local_services_removed_accounts_retained") else 1

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""C005 root operator transaction. No new public listener or unrelated service mutation."""
import argparse
import contextlib
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import pwd
import shutil
import stat
import subprocess as sp
import sys
import time

import c002 as base
import c004_config as c4cfg
import c004_runtime as c4rt

ROOT=base.ROOT
sys.path.insert(0,str(ROOT/"src"))
from tethys_search import fetch_browser as fb
from tethys_search.fetch_policy import (FetchError,PROFILES,target,public_ipv4,network_guard,
                                        visual_guard,system_resolvers)
from tethys_search.fetch_filters import validate_allow
from tethys_search.fetch_snapshot import download_snapshot,load_snapshot
from tethys_search.fetch_job import validate_job

STATE=Path("/etc/tethys-search/c005")
VISUAL_ROLES=("standard",)
BOUND_PROVIDERS=("google_lens","bing_visual")
RESOLVER_FILE="/etc/resolv.conf"


def resolver_file():
    return os.environ.get("TETHYS_RESOLVER_FILE", RESOLVER_FILE)


def request_of(row):
    """A worker is handed either the whole row or the request itself, depending on which unit
    starts it. Both forms are read the same way, so nothing is assumed about the caller."""
    if not isinstance(row, dict):
        return {}
    request = row.get("request")
    return request if isinstance(request, dict) else row


def visual_job_shape(row):
    """The shape is read from the request the worker was given, not from intent.

    Only the providers whose path needs a browser to make its own top-level document change the
    shape. A visual request answered by a plain path (IQDB, trace.moe) resolves through the
    profile's own DNS server, which the plain guard already accepts; nothing is widened for it.
    """
    request = request_of(row)
    if request.get("operation") != "visual_upload":
        return False
    return request.get("provider") in BOUND_PROVIDERS
LIB=Path("/usr/local/lib/tethys-search-c005")
RUN=Path("/run/tethys-c005-control")
RECEIPT=Path("/var/lib/tethys-search/acceptance/C005.json")
C004=RECEIPT.with_name("C004.json")
C004_REV="7b9269868cd7599ee8e89b17f715536b8818ba27"
C004_SERVICE="tethys-search-c004.service"
# One narrowly scoped operator-only acceptance correction; installed runtime remains pinned.
C005_INITIAL_REV="fcb82627d9c18f6148771dce758a2b0b600c06a5"
C005_RETRIEVAL_REV="2033cf64f69c7539de44d2ae2ffe95d45263629e"
HTML_PROBE_URL="https://www.rfc-editor.org/rfc/rfc2606.html"
ACCOUNT={r:"tsfetch-"+r for r in PROFILES}
TABLE="tethys_c005"
ERRORS=(base.GateError,c4rt.Gate,FetchError,OSError,ValueError,TypeError,KeyError,RuntimeError,sp.TimeoutExpired)

def require(ok,msg):
    base.require(ok,msg)

def call(*args,timeout=30,data=None,check=True):
    p=sp.run(args,input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    if check and p.returncode:
        raise base.GateError(Path(args[0]).name+" failed (exit "+str(p.returncode)+")")
    return p

def out(*args,**kw):
    return call(*args,**kw).stdout.decode().strip()

def trusted(path,directory=False):
    st=path.lstat()
    require((stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)) and
            st.st_uid==0 and not st.st_mode & 0o022,"untrusted C005 state")
    return st

def read_json(path,maximum=1024*1024):
    st=trusted(path)
    require(st.st_size<=maximum,"state exceeds limit")
    obj=json.loads(path.read_text())
    require(isinstance(obj,dict),"invalid local state")
    return obj

def write_json(path,row,mode=0o600,gid=0):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,mode)
    with os.fdopen(fd,"w") as f:
        os.fchmod(f.fileno(),mode)
        os.fchown(f.fileno(),0,gid)
        json.dump(row,f,sort_keys=True,separators=(",",":"))
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())

def save(report):
    base.RECEIPT=RECEIPT
    base.save_receipt(report)

def mem_available():
    return int(next(l.split()[1] for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemAvailable:")))//1024

@contextlib.contextmanager
def lock():
    require(os.geteuid()==0,"operator sudo required")
    RUN.mkdir(mode=0o755,exist_ok=True)
    trusted(RUN,True)
    RUN.chmod(0o755)
    p=RUN/"operator.lock"
    fd=os.open(p,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        require(os.fstat(fd).st_uid==0,"untrusted operator lock")
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise base.GateError("C005 job already running") from None
        yield
    finally:
        os.close(fd)

def c004_state():
    receipt=read_json(C004)
    require(receipt.get("revision")==C004_REV and receipt.get("status")=="local_ready_external_router_test_pending",
            "C004 accepted live receipt required")
    require(receipt.get("checks",{}).get("tor_exit_verified") is True and
            receipt.get("checks",{}).get("private_exit_expected") is True,"C004 network evidence missing")
    require(out("systemctl","is-active",C004_SERVICE)=="active","C004 service inactive")
    require(read_json(c4rt.STATE/"last-runtime.json")=={"stage":"running","status":"ready"},"C004 supervisor not ready")
    meta=read_json(c4rt.STATE/"runtime.json")
    v=c4cfg.validate(meta["config"])
    require(read_json(c4rt.OWNER)=={"config":v},"C004 runtime ownership missing")
    require(set(c4cfg.NS.values())<=c4rt.namespaces(),"C004 namespaces missing")
    for role,ns in c4cfg.NS.items():
        trusted_path=Path("/run/netns")/ns
        require(trusted_path.exists(),"C004 namespace handle missing")
        if role in c4rt.NAMES:
            name=c4rt.NAMES[role]
            require(c4rt.owned(name),"C004 worker ownership differs")
            pid=int(out("docker","inspect","--format","{{.State.Pid}}",name))
            require(pid>1 and os.stat("/proc/"+str(pid)+"/ns/net").st_ino==trusted_path.stat().st_ino,
                    "C004 worker namespace identity differs")
    cid=base.inspect_core()
    require(out("systemctl","is-active","tethys-search-ingress.service")=="active","standard ingress inactive")
    return v,cid,base.fingerprint()

def standard_route(dns):
    routes=json.loads(out("ip","-j","-4","route","show","default"))
    require(len(routes)==1 and "dev" in routes[0],"ambiguous standard default route")
    nic=routes[0]["dev"]
    selected=json.loads(out("ip","-j","-4","route","get",dns))
    require(len(selected)==1 and selected[0].get("dev")==nic,"standard DNS route differs from default")
    require(nic not in ("lo","docker0") and not nic.startswith(("ts4","br-","veth")),"unexpected standard default interface")
    return nic

def account_state():
    row=read_json(STATE/"accounts.json")
    require(set(row)==set(PROFILES),"C005 accounts inventory incomplete")
    for role,name in ACCOUNT.items():
        a=pwd.getpwnam(name)
        require(row[role]=={"uid":a.pw_uid,"gid":a.pw_gid} and a.pw_uid>0 and a.pw_gid>0
                and a.pw_shell=="/usr/sbin/nologin","C005 account identity changed")
    return row

def install():
    require(not any(p.exists() or p.is_symlink() for p in (STATE,LIB,RECEIPT)),"C005 state already exists; use retry or rollback")
    for name in ACCOUNT.values():
        try:
            pwd.getpwnam(name)
        except KeyError:
            pass
        else:
            raise base.GateError("C005 account name already exists")
    require(sys.version_info[:2]==(3,13) and os.uname().machine=="x86_64","locked dependencies require CPython 3.13 amd64")
    require(shutil.disk_usage("/").free>=3*1024**3,"less than 3 GiB disk free")
    require(mem_available()>=1200,"insufficient RAM headroom")
    STATE.mkdir(mode=0o700)
    LIB.mkdir(mode=0o755)
    LIB.chmod(0o755)
    write_json(STATE/"owner.json",{"checkpoint":"C005","revision":base.check_target()})
    report={"checkpoint":"C005","revision":base.check_target(),"status":"installing","checks":{}}
    save(report)
    accounts={}
    stage="accounts"
    try:
        for role,name in ACCOUNT.items():
            call("useradd","--system","--user-group","--no-create-home","--home-dir","/nonexistent",
                 "--shell","/usr/sbin/nologin",name)
            a=pwd.getpwnam(name)
            accounts[role]={"uid":a.pw_uid,"gid":a.pw_gid}
        write_json(STATE/"accounts.json",accounts)
        stage="system_packages"
        packages=("python3-venv","chromium","chromium-sandbox","ca-certificates","fonts-liberation","tcpdump")
        missing=[]
        for name in packages:
            p=call("dpkg-query","-W","-f=${db:Status-Status}",name,check=False)
            if p.returncode or p.stdout.decode().strip()!="installed":
                missing.append(name)
        if missing:
            call("apt-get","update",timeout=180)
            call("env","DEBIAN_FRONTEND=noninteractive","apt-get","install","-y","--no-install-recommends",*missing,timeout=600)
        stage="locked_python_dependencies"
        old_umask=os.umask(0o022)
        try:
            call(sys.executable,"-m","venv",str(LIB/"venv"),timeout=90)
            python=LIB/"venv/bin/python"
            call(str(python),"-m","pip","install","--disable-pip-version-check","--no-input",
                 "--only-binary=:all:","--require-hashes","-r",str(ROOT/"deploy/fetch/requirements.lock"),timeout=300)
            call(str(python),"-m","pip","check",timeout=30)
        finally:
            os.umask(old_umask)
        stage="runtime_files"
        shutil.copytree(ROOT/"src/tethys_search",LIB/"src/tethys_search",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        for d in (LIB/"src",LIB/"src/tethys_search"):
            d.chmod(0o755)
        for p in (LIB/"src/tethys_search").glob("*.py"):
            p.chmod(0o644)
        stage="filter_snapshot"
        snapshot=download_snapshot()
        write_json(LIB/"filter-domains.json",snapshot,0o644)
        manifest={"revision":report["revision"],"files":{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (LIB/"src/tethys_search").glob("*.py")},
                  "lock_sha256":hashlib.sha256((ROOT/"deploy/fetch/requirements.lock").read_bytes()).hexdigest(),
                  "snapshot_sha256":hashlib.sha256((LIB/"filter-domains.json").read_bytes()).hexdigest()}
        write_json(STATE/"manifest.json",manifest)
        stage="offline_tests"
        tests=json.loads(base.run([sys.executable,str(ROOT/"scripts/offline_check.py")],timeout=90))
        require(tests["status"]=="passed" and tests["skipped"]==0,"baseline offline suite failed")
        report["baseline_tests"]=tests
        p=call("env","PYTHONPATH="+str(ROOT/"src"),str(python),"-m","unittest","discover","-s",str(ROOT/"tests/fetch"),"-p","test_*.py",timeout=90,check=False)
        require(p.returncode==0,"C005 offline suite failed")
        import re
        count=re.search(r"Ran (\d+) tests?",p.stderr.decode(errors="replace"))
        require(count and int(count[1])>=23,"C005 offline test inventory incomplete")
        report["fetch_tests"]={"status":"passed","tests_run":int(count[1])}
        report["packages"]={k:out("dpkg-query","-W","-f=${Version}",k) for k in ("chromium","chromium-sandbox","python3-venv")}
        report["filter_domains"]=len(snapshot["domains"])
        report["filter_revision"]=snapshot["revision"]
        report["status"]="installed_smoke_pending"
        save(report)
        return report
    except ERRORS as exc:
        # Keep root-owned package/account inventory for diagnosis and scoped rollback.
        if not (STATE/"accounts.json").exists():
            write_json(STATE/"accounts.json",accounts)
        report.update(status="install_failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,base.GateError):
            report["reason"]=str(exc)
        save(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return None

def installed():
    """Validate the installed dependencies and live production source.

    The historical manifest identifies the installed venv/filter snapshot,
    not the Git revision of each new application deployment.
    """
    base.check_target()
    owner=read_json(STATE/"owner.json")
    manifest=read_json(STATE/"manifest.json")
    require(owner.get("checkpoint")=="C005" and owner.get("revision")==manifest.get("revision"),
            "installed C005 ownership differs")
    trusted(LIB,True)
    trusted(LIB/"filter-domains.json")
    require((LIB/"venv/bin/python").is_file(),"C005 Python runtime missing")
    source=ROOT/"src/tethys_search"
    trusted(ROOT/"src",True)
    trusted(source,True)
    for path in source.glob("*.py"):
        trusted(path)
    require(hashlib.sha256((LIB/"filter-domains.json").read_bytes()).hexdigest()==manifest["snapshot_sha256"],
            "filter snapshot changed")
    require(hashlib.sha256((ROOT/"deploy/fetch/requirements.lock").read_bytes()).hexdigest()==manifest["lock_sha256"],
            "dependency lock changed; refresh the installed venv before deploying")
    account_state()
    return manifest

def accepted_runtime(manifest):
    # The receipt refers to the provisioned network/runtime, not the live
    # application's commit. The profile configuration and namespace checks
    # still decide which requests may actually use isolated routes.
    report=read_json(RECEIPT)
    require(report.get("revision")==manifest["revision"] and
            report.get("status")=="local_fetch_ready_external_gates_pending",
            "C005 runtime not provisioned")
    return report

def unit_names(role):
    return ("tethys-c005-broker-"+role+".service","tethys-c005-job-"+role+".service")

def runtime_dir(role):
    return Path("/run")/("tethys-c005-broker-"+role)

def unit_active(unit):
    return call("systemctl","is-active","--quiet",unit,check=False).returncode==0

def account_processes(uid):
    # /proc inspection avoids matching unrelated process names.
    result=[]
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            line=next(l for l in (p/"status").read_text().splitlines() if l.startswith("Uid:"))
            if uid in map(int,line.split()[1:]):
                result.append(p.name)
        except (FileNotFoundError,ProcessLookupError,PermissionError,StopIteration):
            pass
    return result

def guard_exists():
    return call("nft","list","table","inet",TABLE,check=False).returncode==0

def guard_rules_for(row, uid, nic, dns, extra, resolver_path=None):
    """The rules for one request, decided from the request itself.

    A browser-shape request must make its own top-level document, and it resolves through the
    nameservers its own process reads; the guard has to accept them for that uid. A plain-path
    provider (IQDB, trace.moe) resolves through the profile's own DNS server, which the plain
    guard already accepts, so nothing is widened for it. A job with no route is served through
    the broker and keeps the plain guard.
    """
    if visual_job_shape(row):
        # The path is the one this process reads when nothing else is named.
        resolvers = system_resolvers(resolver_path or RESOLVER_FILE, extra)
        return visual_guard(uid, nic, dns, extra, resolvers)
    return network_guard(uid, nic, dns, extra)


def add_guard_for(row, uid, nic, dns, extra, resolver_file=None):
    """Install the rules decided above, and nothing else."""
    require(not guard_exists(), "C005 nft guard remains; inspect before retry")
    rules = guard_rules_for(row, uid, nic, dns, extra, resolver_file).encode()
    call("nft", "-c", "-f", "-", data=rules)
    call("nft", "-f", "-", data=rules)
    require(guard_exists(), "C005 guard not installed")
    return rules.decode()


def add_guard(uid,nic,dns,extra,resolvers=None):
    require(not guard_exists(),"C005 nft guard remains; inspect before retry")
    # A bound browser resolves through the nameservers its own process reads. A guard that
    # accepts only the profile's DNS server leaves that browser unable to resolve, which is what
    # was measured: the same account was refused name resolution while the path itself was fine.
    # No resolver is added for a job that has no route.
    if resolvers:
        rules=visual_guard(uid,nic,dns,extra,resolvers).encode()
    else:
        rules=network_guard(uid,nic,dns,extra).encode()
    call("nft","-c","-f","-",data=rules)
    call("nft","-f","-",data=rules)
    require(guard_exists(),"C005 nft guard not installed")

def stop_unit(unit):
    # --collect can unload a completed transient unit before stop.
    p=call("systemctl","stop",unit,timeout=25,check=False)
    state=call("systemctl","show",unit,"-p","LoadState","-p","ActiveState",check=False)
    fields=dict(line.split("=",1) for line in state.stdout.decode().splitlines() if "=" in line)
    require(fields.get("LoadState")=="not-found" or fields.get("ActiveState") in ("inactive","failed"),"C005 unit did not stop")

def unit_args(unit,properties):
    args=["systemd-run","--quiet","--collect","--unit="+unit,"--service-type=exec",
          "--setenv=PYTHONPATH="+str(ROOT/"src"),"--setenv=PYTHONDONTWRITEBYTECODE=1",
          "--setenv=PYTHONUNBUFFERED=1","--setenv=LANG=C.UTF-8"]
    return args+["--property="+x for x in properties]

COMMON=["NoNewPrivileges=yes","ProtectSystem=strict","ProtectHome=yes","PrivateTmp=yes",
        "PrivateDevices=yes","ProtectProc=invisible","ProtectKernelTunables=yes",
        "ProtectKernelModules=yes","ProtectControlGroups=yes","RestrictSUIDSGID=yes",
        "LimitCORE=0","MemorySwapMax=0","UMask=0077","KillMode=control-group",
        "TimeoutStopSec=10","InaccessiblePaths=-/run/dbus -/run/systemd/resolve -/run/nscd -/run/docker.sock -/run/user"]

def check_job_admission(role,smoke,admission):
    # Trusted in-process operator only; not a CLI JSON or worker field.
    if role=="standard":
        require(admission is None,"unexpected profile verifier")
        return
    if smoke is True and admission is None:
        return
    require(smoke is False and os.geteuid()==0 and callable(admission),
            "private/Tor arbitrary payload admission pending external router/gateway gates")
    require(admission(role) is True,"profile runtime admission failed")

def job_run(row,allow=(),smoke=False,admission=None):
    row=validate_job(row)
    role=row["profile"]
    check_job_admission(role,smoke,admission)
    require(mem_available()>=1000,"insufficient RAM headroom for C005 job")
    v,standard_id,fingerprint=c004_state()
    a=account_state()[role]
    user=ACCOUNT[role]
    broker,job=unit_names(role)
    path=runtime_dir(role)/"broker.sock"
    config_path=RUN/(role+".json")
    require(not unit_active(broker) and not unit_active(job) and not runtime_dir(role).exists()
            and not config_path.exists() and not account_processes(a["uid"]),"C005 stale job state")
    require(not guard_exists(),"C005 stale nft guard")
    extra=tuple(ipaddress.IPv4Network(x) for x in v["blocked_public"])
    extra=tuple(ipaddress.collapse_addresses((*extra,ipaddress.IPv4Interface(v["address"]).network)))
    dns=v["dns"]
    public_ipv4(dns,extra)
    allowed=validate_allow(list(allow) if isinstance(allow,tuple) else allow)
    tor_proxy=[c4cfg.TRANSIT["tor"][1],9050] if role=="tor" else None
    write_json(config_path,{"profile":role,"dns":dns,"extra":[str(n) for n in extra],
                            "tor_proxy":tor_proxy,"allow":list(allowed),"adblock":True},0o640,a["gid"])
    guard=False
    stage="guard"
    python=str(LIB/"venv/bin/python")
    try:
        if role=="standard":
            # One decision path: the same function the tests assert.
            add_guard_for(row, a["uid"], standard_route(dns), dns, extra)
            guard=True
        stage="broker_start"
        check_job_admission(role,smoke,admission)
        props=COMMON+["User="+user,"Group="+user,"RuntimeDirectory="+runtime_dir(role).name,
                      "RuntimeDirectoryMode=0770","MemoryMax=128M","TasksMax=24",
                      "RuntimeMaxSec=110","RestrictAddressFamilies=AF_UNIX AF_INET AF_NETLINK",
                      "StandardOutput=null","StandardError=null"]
        if role!="standard":
            props+=["NetworkNamespacePath=/run/netns/"+c4cfg.NS[role],
                    "BindsTo="+C004_SERVICE,"After="+C004_SERVICE]
        call(*unit_args(broker,props),python,"-m","tethys_search.fetch_broker",str(config_path),str(path),timeout=15)
        deadline=time.monotonic()+12
        while not path.exists() and time.monotonic()<deadline and unit_active(broker):
            time.sleep(.2)
        require(path.is_socket(),"C005 broker socket not ready")
        pid=int(out("systemctl","show",broker,"-p","MainPID","--value"))
        require(pid>1,"C005 broker PID missing")
        expected=Path("/proc/1/ns/net") if role=="standard" else Path("/run/netns")/c4cfg.NS[role]
        require(Path("/proc",str(pid),"ns/net").stat().st_ino==expected.stat().st_ino,"C005 broker namespace mismatch")
        if role=="standard":
            require(guard_exists(),"C005 standard guard disappeared")
        # A distinct dynamic UID sees only the selected broker group. Browser
        # and all HTML parsing run in a namespace with no external interface.
        stage="offline_job"
        jobdir="tethys-c005-job-"+role
        # Which shape this job may use is decided by the tested function, not by preference:
        # a visual job needs the browser to make its own document, so it runs as the account uid
        # the guard is keyed on and is bound to the profile's exit. Anything else keeps the
        # existing shape, a namespace with no external interface served through the broker.
        visual = bool((row.get("request") or {}).get("operation") == "visual_upload") and role in VISUAL_ROLES
        props = fb.job_properties(role, uid=a["uid"], visual=visual,
                                  bound_exit=c4cfg.NS.get(role) if visual else None,
                                  guard_active=bool(guard))
        jprops=props+["RuntimeDirectory="+jobdir,"RuntimeDirectoryMode=0700",
                      "MemoryMax=768M","TasksMax=192","CPUQuota=150%","RuntimeMaxSec=95",
                      "RestrictAddressFamilies=AF_UNIX AF_INET AF_NETLINK",
                      "StandardError=null"]
        jprops=[x+" -/run/netns" if x.startswith("InaccessiblePaths=") else x for x in jprops]
        jargs=unit_args(job,jprops)+["--wait","--pipe",
              "--setenv=HOME=/run/"+jobdir,"--setenv=XDG_CACHE_HOME=/run/"+jobdir+"/cache",
              "--setenv=PLAYWRIGHT_BROWSERS_PATH=0"]
        p=call(*jargs,python,"-m","tethys_search.fetch_job",str(path),"/usr/bin/chromium",
               data=json.dumps(row).encode(),timeout=105,check=False)
        require(p.returncode==0,"C005 offline job failed")
        require(0<len(p.stdout)<=1024*1024,"C005 result exceeds limit")
        result=json.loads(p.stdout)
        require(isinstance(result,dict) and result.get("status") in ("ok","partial","unavailable","blocked","rate_limited","insufficient"),
                "C005 result schema differs")
        if "profile" in result:
            require(result["profile"]==role,"C005 result profile mismatch")
        stage="profile_postflight"
        check_job_admission(role,smoke,admission)
        return result
    except ERRORS as exc:
        return {"status":"unavailable","profile":role,"error":"runtime_"+stage,
                "runtime_error_type":type(exc).__name__,
                "runtime_reason":str(exc) if isinstance(exc,base.GateError) else ""}
    finally:
        # Stop both units independently, even if one of them fails cleanup.
        errors=[]
        for unit in (job,broker):
            try:
                stop_unit(unit)
            except ERRORS:
                errors.append("unit_stop")
        require(not errors and not account_processes(a["uid"]),"C005 runtime processes remain; guard retained")
        if guard:
            call("nft","delete","table","inet",TABLE)
        require(not guard_exists(),"C005 guard cleanup incomplete")
        config_path.unlink(missing_ok=True)
        require(not runtime_dir(role).exists(),"C005 broker runtime directory remains")
        require(base.inspect_core()==standard_id and base.fingerprint()==fingerprint,"standard core changed")

def summary(result):
    return {k:result[k] for k in ("status","profile","http_status","elapsed_ms","method","truncated","error","render","runtime_error_type","runtime_reason") if k in result} | {
        "chars":len(result.get("markdown",""))}

def fixed(role,url,mode="auto"):
    return job_run({"url":url,"profile":role,"mode":mode},smoke=True)

def html_checks(result,role,rendered=False):
    import re
    # The RFC Editor legacy HTML may use a short <title> (or none).
    # Verify the stable document identity in the extracted content instead.
    title=" ".join(result.get("title","").split()).casefold()
    markdown=" ".join(result.get("markdown","").split()).casefold()
    method=result.get("method","")
    return {
        "status_ok":result.get("status")=="ok",
        "profile_matches":result.get("profile")==role,
        "http_200":result.get("http_status")==200,
        "html_mime":result.get("content_type") in ("text/html","application/xhtml+xml"),
        "rfc_number":bool(re.search(r"\b(?:rfc|request for comments:)\s*2606\b",title+" "+markdown)),
        "rfc_heading":"reserved top level dns names" in markdown,
        "rfc_domains":all(domain in markdown for domain in ("example.com","example.net","example.org")),
        "body_complete":result.get("truncated") is False and len(markdown)>=1000,
        "method_matches":method.startswith("chromium+") if rendered else method=="dom_markdown",
    }

def html_evidence(result,role,rendered=False):
    return all(html_checks(result,role,rendered).values())

def chromium_checks(result,role):
    checks=html_checks(result,role,True)
    sandbox=result.get("render",{}).get("sandbox",{})
    checks.update({"sandbox_"+key:sandbox.get(key) is True for key in
            ("seccomp","namespace_or_suid","pid_namespace","network_namespace")})
    checks["browser_served_document"]=result.get("render",{}).get("served",0)>=1
    return checks

def chromium_evidence(result,role):
    return all(chromium_checks(result,role).values())

def acceptance_fixture():
    # RFC 2606's legacy preformatted document carries identity in its body.
    # A missing or generic HTML title must not cause a false rejection.
    body=("Request for Comments: 2606\n\nReserved Top Level DNS Names\n"
          + "DNS documentation examples. "*50 + "\nexample.com\nexample.net\nexample.org")
    good={"status":"ok","profile":"standard","http_status":200,"content_type":"text/html",
          "title":"RFC 2606","markdown":body,"method":"dom_markdown","truncated":False}
    for title in ("RFC 2606","RFC 2606 - Reserved Top Level DNS Names",""):
        require(html_evidence(good|{"title":title},"standard"),"HTML gate regression fixture failed")
    for bad in ({"markdown":"unrelated page"},{"markdown":body.replace("example.net","unrelated")},
                {"markdown":body.replace("Reserved Top Level DNS Names","unrelated")},
                {"markdown":body.replace("2606","2607"),"title":"RFC 2607"},
                {"http_status":403},{"profile":"tor"},{"status":"partial"},
                {"content_type":"application/json"},{"truncated":True},{"method":"json"}):
        require(not html_evidence(good|bad,"standard"),"HTML gate negative fixture failed")
    browser=good|{"method":"chromium+dom_markdown","render":{"served":1,"sandbox":{
        k:True for k in ("seccomp","namespace_or_suid","pid_namespace","network_namespace")}}}
    require(chromium_evidence(browser,"standard"),"Chromium gate regression fixture failed")
    for key in browser["render"]["sandbox"]:
        bad=browser|{"render":browser["render"]|{"sandbox":browser["render"]["sandbox"]|{key:False}}}
        require(not chromium_evidence(bad,"standard"),"Chromium sandbox negative fixture failed")
    require(not chromium_evidence(browser|{"render":browser["render"]|{"served":0}},"standard"),
            "Chromium empty render fixture failed")

def smoke(report):
    acceptance_fixture()
    v,cid,fingerprint=c004_state()
    report["acceptance_revision"]=base.check_target()
    report["html_probe_url"]=HTML_PROBE_URL
    report["status"]="smoke_running"
    for key in ("error_type","reason","completed_utc","not_verified"):
        report.pop(key,None)
    report["checks"]={}
    report["probes"]={}
    save(report)
    try:
        for role in PROFILES:
            url="https://check.torproject.org/api/ip" if role=="tor" else "https://api.ipify.org?format=json"
            result=fixed(role,url,"full")
            report["probes"][role+"_exit"]=summary(result)
            report["checks"][role+"_exit"]=False
            if result.get("status")!="ok":
                save(report)
                continue
            row=json.loads(result["markdown"])
            observed=public_ipv4(row["IP"] if role=="tor" else row["ip"])
            require((row.get("IsTor") is True) if role=="tor" else
                    (observed==v["expected_exit"] if role=="private" else observed!=v["expected_exit"]),
                    role+" fetch exit policy mismatch")
            report["checks"][role+"_exit"]=True
            result=fixed(role,HTML_PROBE_URL,"documentation")
            evidence=html_checks(result,role)
            report["probes"][role+"_html"]=summary(result)|{"gate":evidence,"title":result.get("title","")[:300],"content_type":result.get("content_type")}
            report["checks"][role+"_html"]=all(evidence.values())
            save(report)
        if report["checks"].get("standard_exit"):
            result=fixed("standard","https://docs.python.org/3/library/ipaddress.html","documentation")
            report["probes"]["documentation"]=summary(result)
            report["checks"]["documentation"]=result.get("status")=="ok" and len(result.get("markdown",""))>=1000
            result=fixed("standard","https://www.google-analytics.com/analytics.js","full")
            report["probes"]["adblock"]=summary(result)
            report["checks"]["adblock"]=result.get("status")=="blocked" and result.get("error")=="tracker_domain"
            save(report)
        for role in PROFILES:
            if not report["checks"].get(role+"_exit"):
                continue
            result=fixed(role,HTML_PROBE_URL,"rendered")
            evidence=chromium_checks(result,role)
            report["probes"][role+"_chromium"]=summary(result)|{"gate":evidence,"title":result.get("title","")[:300],"content_type":result.get("content_type")}
            report["checks"][role+"_chromium"]=all(evidence.values())
            save(report)
        expected={r+"_"+g for r in PROFILES for g in ("exit","html","chromium")}|{"documentation","adblock"}
        require(all(report["checks"].get(k) is True for k in expected),"one or more C005 acceptance gates failed")
        require(base.inspect_core()==cid and base.fingerprint()==fingerprint,"standard core changed")
        report["checks"]["standard_unchanged"]=True
        report["status"]="local_fetch_ready_external_gates_pending"
        report["not_verified"]=["external_router_tunnel_loss","live_packet_capture","reboot_docker_restart",
                                "future_gateway_auth_and_profile_binding","full_onion_coverage","broad_dynamic_site_coverage",
                                "full_ABP_rule_semantics","reverse_image","quick_lookup"]
        report["completed_utc"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
        save(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 0
    except ERRORS as exc:
        report.update(status="smoke_failed",error_type=type(exc).__name__)
        if isinstance(exc,base.GateError):
            report["reason"]=str(exc)
        save(report)
        print(json.dumps(report,sort_keys=True),flush=True)
        return 1

def apply():
    c004_state()
    report=install()
    return smoke(report) if report else 1

def retry():
    manifest=installed()
    report=read_json(RECEIPT)
    require(report.get("revision")==manifest["revision"],"C005 receipt runtime revision differs")
    require(report.get("status") in ("smoke_failed","installed_smoke_pending"),"C005 retry not applicable")
    return smoke(report)

def fetch():
    manifest=installed()
    report=accepted_runtime(manifest)
    raw=sys.stdin.buffer.read(16385)
    require(len(raw)<=16384,"request exceeds limit")
    row=json.loads(raw)
    require(isinstance(row,dict),"invalid request")
    allow=row.pop("adblock_allow",[])
    result=job_run(row,allow=allow)
    print(json.dumps(result,ensure_ascii=False),flush=True)
    return 0 if result.get("status") in ("ok","partial") else 1

def verify():
    manifest=installed()
    c004_state()
    report=accepted_runtime(manifest)
    require(not guard_exists() and all(not unit_active(u) for r in PROFILES for u in unit_names(r)),"C005 stale runtime")
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0

def rollback():
    # Keep reviewed dependencies, filter snapshot and locked accounts; disable
    # use through the receipt. No automatic deletion of accounts or apt packages.
    owner=read_json(STATE/"owner.json")
    require(owner.get("checkpoint")=="C005","foreign C005 state")
    for role in PROFILES:
        for u in reversed(unit_names(role)):
            stop_unit(u)
        (RUN/(role+".json")).unlink(missing_ok=True)
    accounts=read_json(STATE/"accounts.json")
    require(all(not account_processes(a["uid"]) for a in accounts.values()),"C005 processes remain")
    # Never delete an unverified stale firewall table. Normal job cleanup
    # removes it; an interrupted root operator requires separate review.
    require(not guard_exists(),"C005 stale guard retained for review")
    report=read_json(RECEIPT)
    report["status"]="rolled_back"
    save(report)
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("apply","retry","verify","fetch","rollback"))
    args=parser.parse_args()
    os.umask(0o077)
    try:
        base.check_target()
        with lock():
            return {"apply":apply,"retry":retry,"verify":verify,"fetch":fetch,"rollback":rollback}[args.action]()
    except ERRORS as exc:
        label=str(exc) if isinstance(exc,(base.GateError,FetchError)) else ""
        print("C005_FAILED",type(exc).__name__,label,flush=True)
        return 1

if __name__=="__main__":
    sys.exit(main())

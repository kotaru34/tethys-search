#!/usr/bin/env python3
"""Deploy one production checkout; preserve the independent developer checkout."""
import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
from pathlib import Path
import shutil
import stat
import subprocess as sp
import sys
import tempfile
import time
import urllib.request

SOURCE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SOURCE/"src"))
from tethys_remote.ingress import integrated_family_config,remove_ai_rate_limits

BASE=Path("/opt/tethys-search")
CORE_CONFIG=Path("/etc/tethys-search/standard/core-config")
CORE_SETTINGS=CORE_CONFIG/"settings.yml"
LEGACY=(Path("/opt/tethys-search-evidence"),Path("/opt/tethys-search-transport"))
OLD_DEV=Path("/opt/tethys-search-q")
DEV=Path("/opt/tethys-search-dev")
LOCAL=Path("/etc/tethys-c008/local.json")
LM=LOCAL.with_name("installed.json")
RM=Path("/etc/tethys-c008-remote/installed.json")
NGINX=Path("/etc/tethys-search/ingress/nginx.conf")
FILES=(LOCAL,LM,RM,NGINX)
FAULT=Path("/run/tethys-c008-backend-fault")
RUN=Path("/run/tethys-c005-control")
INGRESS="tethys-search-ingress.service"
BACKUP_ROOT=Path("/var/lib/tethys-search")
SOCKETS=["tethys-c008-backend.socket","tethys-c008-gateway.socket",
         "tethys-c008-remote-model.socket","tethys-c008-remote-consent.socket"]
SERVICES=[s.replace(".socket",".service") for s in SOCKETS]

def cmd(*args,check=True,**kwargs):
    return sp.run([str(x) for x in args],check=check,text=True,**kwargs)
def git(path,*args):
    return cmd("git","-c","safe.directory="+str(path),"-C",path,*args,stdout=sp.PIPE).stdout.strip()
def digest(data):
    return hashlib.sha256(data).hexdigest()
def encode(row):
    return (json.dumps(row,sort_keys=True,separators=(",",":"))+"\n").encode()
def system(*args):
    cmd("systemctl",*args)
def trusted_file(path):
    st=path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
        raise RuntimeError(f"Untrusted config file: {path}")
    return st
def write(path,data,metadata):
    fd,name=tempfile.mkstemp(prefix=".tethys-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as stream:
            os.fchmod(stream.fileno(),stat.S_IMODE(metadata.st_mode))
            os.fchown(stream.fileno(),metadata.st_uid,metadata.st_gid)
            stream.write(data);stream.flush();os.fsync(stream.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)
def verify_idle(c):
    if c.guard_exists():
        raise RuntimeError("C005 network guard remains; diagnose the active/stale worker before replacing")
    for role,account in c.account_state().items():
        if c.account_processes(account["uid"]) or (RUN/(role+".json")).exists():
            raise RuntimeError(f"Active or stale C005 worker: {role}")
def config_for(revision,c,old,unit_paths):
    local=json.loads(old[LOCAL]);lm=json.loads(old[LM]);rm=json.loads(old[RM])
    # Renew the profile binding from actual local namespace/route/firewall
    # inventory, not from stale revision receipts or provider smoke requests.
    if "profile_search" in local:
        from tethys_quality.profile_search import runtime_seal
        local["profile_search"]["runtime_sha256"]=runtime_seal(c)
    local["revision"]=revision
    local_bytes=encode(local);lm.update(revision=revision,config_sha256=digest(local_bytes))
    ingress=old[NGINX].decode()
    if "zone=ai_total" in ingress:ingress=remove_ai_rate_limits(ingress)
    ingress=relocate(integrated_family_config(ingress)).encode()
    rm.update(revision=revision,candidate=digest(ingress))
    units={p:relocate(data.decode()).encode() for p,data in old.items() if p not in FILES}
    for manifest in (lm,rm):
        for name in manifest.get("units",{}):
            path=unit_paths.get(name)
            if path in units:
                manifest["units"][name]=digest(units[path])
    return {LOCAL:local_bytes,LM:encode(lm),RM:encode(rm),NGINX:ingress,**units}
def standard_settings():
    from tethys_quality.policy import extended_production_settings,VIDEO_EXPERIMENTS
    # Retain only the explicit supported video pool; everything else comes
    # from Git (never from the previously modified UI/configuration).
    try:
        row=json.loads(CORE_SETTINGS.read_bytes())
        extras=[e["name"] for e in row.get("engines",[]) if isinstance(e,dict)
                and e.get("name") in VIDEO_EXPERIMENTS and e.get("disabled") is False]
        extras=list(dict.fromkeys(extras))[:2]
    except (ValueError,TypeError,AttributeError):
        extras=[]
        print("Previous settings are not generated JSON; restoring the default engine pool.",flush=True)
    return encode(extended_production_settings(extras))

def core_compose(*args):
    # The canonical compose declares the existing project name. Recreate
    # only core, not the ingress or Docker network used by other profiles.
    cmd("docker","compose","-f",BASE/"deploy/searxng/compose.yml",*args)

def wait_core(c):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        try:
            with opener.open("http://127.0.0.1:8080/",timeout=3) as response:
                if response.status==200:
                    c.base.inspect_core()
                    return
        except (OSError,ValueError,RuntimeError,sp.SubprocessError):
            pass
        time.sleep(2)
    raise RuntimeError("Fresh SearXNG core did not become ready; see docker compose logs core")

def install_core_config(backup,settings):
    directory=CORE_CONFIG.stat()
    metadata=CORE_SETTINGS.stat()
    shutil.move(str(CORE_CONFIG),str(backup/"core-config"))
    CORE_CONFIG.mkdir(mode=stat.S_IMODE(directory.st_mode))
    os.chown(CORE_CONFIG,directory.st_uid,directory.st_gid)
    write(CORE_SETTINGS,settings,metadata)

def relocate(text):
    return re.sub(r"/opt/tethys-search-(?:evidence|transport)(?=$|[/\s;\"'])",
                  str(BASE),text)

def service_paths():
    # Keep local overrides and existing sandbox/UID configuration. Rewrite
    # only references to old checkouts, including effective drop-in files.
    units={}
    paths=set()
    for name in SOCKETS+SERVICES:
        path=cmd("systemctl","show",name,"-p","FragmentPath","--value",stdout=sp.PIPE).stdout.strip()
        if not path:
            raise RuntimeError(f"Missing installed unit: {name}")
        units[name]=Path(path)
        paths.add(Path(path))
        extras=cmd("systemctl","show",name,"-p","DropInPaths","--value",stdout=sp.PIPE).stdout.strip()
        paths.update(map(Path,shlex.split(extras)))
    return units,paths

def stage_clone(revision,origin,*,dev=False):
    target=Path(tempfile.mkdtemp(prefix=".tethys-deploy-",dir="/opt"))
    try:
        target.rmdir()
        cmd("git","-c","init.defaultBranch=main","clone","--quiet","--no-local","--no-hardlinks",SOURCE,target)
        if dev:
            git(target,"checkout","-B","main",revision)
        else:
            git(target,"checkout","--detach",revision)
        git(target,"remote","set-url","origin",origin)
        if dev:
            git(target,"config","branch.main.remote","origin")
            git(target,"config","branch.main.merge","refs/heads/main")
        for directory,dirs,files in os.walk(target):
            os.chmod(directory,0o755)
            for name in files:
                p=Path(directory)/name
                if not p.is_symlink():p.chmod(0o755 if p.stat().st_mode&0o111 else 0o644)
        if git(target,"status","--porcelain","--untracked-files=all"):
            raise RuntimeError("Replacement checkout is not clean")
        if dev:
            uid=int(os.environ.get("SUDO_UID",os.getuid()))
            gid=int(os.environ.get("SUDO_GID",os.getgid()))
            if uid==0 and OLD_DEV.exists():
                uid,gid=OLD_DEV.stat().st_uid,OLD_DEV.stat().st_gid
            for directory,dirs,files in os.walk(target):
                os.chown(directory,uid,gid)
                for name in files:os.chown(Path(directory)/name,uid,gid,follow_symlinks=False)
        return target
    except BaseException:
        if target.exists():shutil.rmtree(target)
        raise

def needs_preservation(dev,previous_revision):
    if not dev.exists():
        return False
    # An existing Git branch, local commits or uncommitted changes belong
    # to Yuki. Never reset them just to deploy production.
    return (git(dev,"status","--porcelain","--untracked-files=all")!="" or
            git(dev,"rev-parse","HEAD")!=previous_revision or
            cmd("git","-c","safe.directory="+str(dev),"-C",dev,"symbolic-ref","-q","HEAD",
                check=False,stdout=sp.PIPE).returncode==0)

def local_preflight():
    # A single local check: load the actual installed production operator,
    # verify the provisioned runtime, and ensure the new revision is usable.
    cmd("/usr/bin/python3","-I","-B","-c",
        "import sys;sys.path.insert(0,'/opt/tethys-search/scripts');"
        "import c006_c007 as op;op.preflight()")

def local_socket_check():
    # Exercise actual socket activation and the new Python paths with
    # deliberately invalid operations; these cannot reach a provider.
    backend_code=(
        "import sys;sys.path.insert(0,'/opt/tethys-search/src');"
        "from tethys_evidence.gateway_wire import exchange;"
        "r=exchange('/run/tethys-c008/backend.sock',{},expected_uid=0,wait=10);"
        "assert r.get('status')=='invalid_request',r")
    cmd("/usr/sbin/runuser","-u","tethys-c008-gateway","--","/usr/bin/python3","-I","-B","-c",backend_code,timeout=20)
    http_code=r"""import json,socket
for role,path,action in (('model','/v1/tool','execute'),('consent','/v1/consent','attachment_remove')):
    body=json.dumps(dict(action=action,user='deploy_check',chat='deploy_check',request={})).encode()
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(15)
        conn.connect('/run/tethys-c008-remote/'+role+'.sock')
        conn.sendall(('POST '+path+' HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: '+str(len(body))+'\r\nConnection: close\r\n\r\n').encode()+body)
        chunks=[]
        while True:
            chunk=conn.recv(4096)
            if not chunk:break
            chunks.append(chunk)
        reply=b''.join(chunks)
        assert reply.startswith(b'HTTP/1.1 200 '),reply[:100]
        assert json.loads(reply.split(b'\r\n\r\n',1)[1])['status'] in ('blocked','invalid_request','unsupported')
"""
    cmd("/usr/sbin/runuser","-u","www-data","--","/usr/bin/python3","-I","-B","-c",http_code,timeout=40)

def replacement(reset_core=False):
    revision=git(SOURCE,"rev-parse","HEAD")
    origin=git(SOURCE,"remote","get-url","origin")
    if git(SOURCE,"status","--porcelain","--untracked-files=all"):
        raise RuntimeError("Run from a fresh clean clone")
    if SOURCE.resolve() in (BASE,DEV,OLD_DEV,*LEGACY):
        raise RuntimeError("Run replacement from a temporary clone, not a working checkout")
    for path in (BASE,DEV,OLD_DEV,*LEGACY):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise RuntimeError(f"Unexpected checkout path: {path}")
    if not BASE.is_dir():
        raise RuntimeError("Missing installed production checkout")
    unit_paths,units=service_paths()
    metadata={p:trusted_file(p) for p in (*FILES,*units)}
    old={p:p.read_bytes() for p in metadata}
    previous_revision=json.loads(old[LOCAL])["revision"]
    preserve_dev=not DEV.exists() and needs_preservation(OLD_DEV,previous_revision)
    # Use the new candidate operator against the existing runtime, not a
    # hard-coded historical checkout HEAD. No remote provider probe.
    sys.path.insert(0,str(SOURCE/"scripts"))
    import c005 as c
    c.accepted_runtime(c.installed())
    if sp.run(["systemctl","is-active","--quiet",c.C004_SERVICE]).returncode:
        print("Starting existing Private/Tor profile supervisor...",flush=True)
        system("start",c.C004_SERVICE)
    c.c004_state()
    clean_settings=standard_settings() if reset_core else None
    backup=Path(tempfile.mkdtemp(prefix="replace-"+time.strftime("%Y%m%d-%H%M%S")+"-"+revision[:10]+"-",
                                dir=BACKUP_ROOT))
    for path,data in old.items():
        dest=backup/("cfg-"+str(path).lstrip("/").replace("/","--"))
        dest.write_bytes(data);dest.chmod(0o600)
    stage=[];moved=[];written=[];stopped=False;started=False;fault_saved=False;core_stopped=False;dev_moved=False;dev_created=False
    def archive(path):
        dest=backup/path.name
        shutil.move(str(path),str(dest));moved.append((path,dest))
    try:
        prod=stage_clone(revision,origin)
        stage.append(prod)
        dev=None
        if not DEV.exists() and not preserve_dev:
            dev=stage_clone(revision,origin,dev=True)
            stage.append(dev)
        with c.lock():
            verify_idle(c)
            stopped=True
            system("stop",*SOCKETS)
            system("stop",*SERVICES)
            verify_idle(c)
            if reset_core:
                print("Recreating clean Standard SearXNG core...",flush=True)
                core_compose("stop","core")
                core_stopped=True
                install_core_config(backup,clean_settings)
                core_compose("up","-d","--force-recreate","--no-deps","core")
                wait_core(c)
            new=config_for(revision,c,old,unit_paths)
            temp=backup/"nginx.candidate"
            temp.write_bytes(new[NGINX])
            cmd("/usr/sbin/nginx","-t","-c",temp)
            if FAULT.exists():
                shutil.copy2(FAULT,backup/"backend-fault")
                FAULT.unlink();fault_saved=True
            # One production checkout, rooted at the existing compose path.
            for path in (BASE,*LEGACY):
                if path.exists():archive(path)
            os.rename(prod,BASE)
            # Update active systemd files, nginx aliases and local manifests.
            for path,data in new.items():
                if data!=old[path]:
                    written.append(path)
                    write(path,data,metadata[path])
            system("daemon-reload")
            local_preflight()
            if preserve_dev:
                os.rename(OLD_DEV,DEV);dev_moved=True
            else:
                if OLD_DEV.exists():archive(OLD_DEV)
                if dev is not None:
                    os.rename(dev,DEV);dev_created=True
        system("kill","--kill-whom=main","--signal=HUP",INGRESS)
        started=True
        system("start",*SOCKETS)
        for name in SOCKETS:system("is-active","--quiet",name)
        system("is-active","--quiet",INGRESS)
        local_socket_check()
        print(f"REPLACED {revision}\nProduction: {BASE}\nDevelopment: {DEV}\nBackup: {backup}\nNo upstream provider tests were run.")
        if preserve_dev:print("Existing development branch/changes preserved without reset.")
    except BaseException:
        print(f"Replacement failed; restoring previous deployment. Backup: {backup}",file=sys.stderr)
        if started:
            system("stop",*SOCKETS,*SERVICES)
        if dev_moved:
            os.rename(DEV,OLD_DEV)
        if dev_created:
            shutil.move(str(DEV),str(backup/"failed-dev"))
        for path,saved in reversed(moved):
            if path.exists():shutil.move(str(path),str(backup/("failed-"+path.name)))
            shutil.move(str(saved),str(path))
        if core_stopped:
            try:
                core_compose("stop","core")
                if (backup/"core-config").exists():
                    if CORE_CONFIG.exists():shutil.move(str(CORE_CONFIG),str(backup/"failed-core-config"))
                    shutil.move(str(backup/"core-config"),str(CORE_CONFIG))
                core_compose("up","-d","--force-recreate","--no-deps","core")
                wait_core(c)
            except Exception as rollback_error:
                print(f"Core rollback failed: {rollback_error}; configuration backup: {backup}",file=sys.stderr)
        for path in written:write(path,old[path],metadata[path])
        if written:
            system("daemon-reload")
            system("kill","--kill-whom=main","--signal=HUP",INGRESS)
        if fault_saved and not FAULT.exists():shutil.copy2(backup/"backend-fault",FAULT)
        if stopped:system("start",*SOCKETS)
        raise
    finally:
        for path in stage:
            if path.exists():shutil.rmtree(path)

def main():
    if os.geteuid()!=0:raise SystemExit("Run as root")
    # Prevent parallel replacements; no external provider probe or checkpoint
    # approval is required to deploy.
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset-core",action="store_true",help="also rebuild Standard SearXNG and reset its settings from Git")
    args=parser.parse_args()
    os.umask(0o022)
    with open("/run/tethys-search-replace.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        replacement(args.reset_core)
if __name__=="__main__":main()

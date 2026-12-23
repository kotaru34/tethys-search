#!/usr/bin/env python3
"""Replace the deployed search from a clean Git revision and pinned SearXNG image.
Preserve C005, credentials, network and service accounts. Back up the old
checkouts and the complete Standard core configuration.
"""
import argparse
import fcntl
import hashlib
import json
import os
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
TREES=[Path("/opt/tethys-search-evidence"),Path("/opt/tethys-search-transport")]
WORKTREE=Path("/opt/tethys-search-q")
LOCAL=Path("/etc/tethys-c008/local.json")
LM=LOCAL.with_name("installed.json")
RM=Path("/etc/tethys-c008-remote/installed.json")
NGINX=Path("/etc/tethys-search/ingress/nginx.conf")
FILES=(LOCAL,LM,RM,NGINX)
FAULT=Path("/run/tethys-c008-backend-fault")
RUN=Path("/run/tethys-c005-control")
INGRESS="tethys-search-ingress.service"
SOCKETS=["tethys-c008-backend.socket","tethys-c008-gateway.socket",
         "tethys-c008-remote-model.socket","tethys-c008-remote-consent.socket"]
SERVICES=[s.replace(".socket",".service") for s in SOCKETS]
C005_REVISIONS=("2033cf64f69c7539de44d2ae2ffe95d45263629e","22a2722297d217e359d5c0bf0f396f83f0558fe7")

def cmd(*args,**kwargs):
    return sp.run([str(x) for x in args],check=True,text=True,**kwargs)
def git(path,*args):
    return cmd("git","-C",path,*args,stdout=sp.PIPE).stdout.strip()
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
def config_for(revision,c,old):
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
    ingress=integrated_family_config(ingress).encode()
    rm.update(revision=revision,candidate=digest(ingress))
    return {LOCAL:local_bytes,LM:encode(lm),RM:encode(rm),NGINX:ingress}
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

def replacement():
    revision=git(SOURCE,"rev-parse","HEAD")
    origin=git(SOURCE,"remote","get-url","origin")
    if git(SOURCE,"status","--porcelain","--untracked-files=all"):
        raise RuntimeError("Run from a fresh clean clone")
    if git(BASE,"rev-parse","HEAD") not in C005_REVISIONS:
        raise RuntimeError("Installed foundational C005 checkout is incompatible; preserve it and inspect first")
    if git(BASE,"status","--porcelain","--untracked-files=all"):
        raise RuntimeError("Foundational C005 checkout has local edits; replace only after reviewing it")
    # Ensure full history contains the foundational commits used by the
    # existing operator. No shallow clone or checkout of a guessed old SHA.
    for ref in C005_REVISIONS:git(SOURCE,"cat-file","-e",ref+"^{commit}")
    metadata={p:trusted_file(p) for p in FILES}
    old={p:p.read_bytes() for p in FILES}
    trees=TREES+([WORKTREE] if WORKTREE.exists() else [])
    for path in trees:
        if not path.is_dir() or path.is_symlink():raise RuntimeError(f"Missing installed tree: {path}")
    sys.path.insert(0,str(BASE/"scripts"))
    import c005 as c
    # The private/Tor supervisor is an installed runtime dependency. A reboot
    # or Docker restart may leave it inactive; restore the existing service
    # before staging the replacement, not through historical migrations.
    if sp.run(["systemctl","is-active","--quiet",c.C004_SERVICE]).returncode:
        print("Starting existing Private/Tor profile supervisor...",flush=True)
        try:
            system("start",c.C004_SERVICE)
        except sp.CalledProcessError:
            sp.run(["systemctl","status","--no-pager","-l",c.C004_SERVICE],check=False)
            sp.run(["journalctl","-u",c.C004_SERVICE,"-n","40","--no-pager"],check=False)
            raise
    c.c004_state()
    clean_settings=standard_settings()
    # Refuse to interrupt a running backend job, but a stale error marker
    # alone is recoverable after stopped services + verified idle state.
    # C005 creates and validates its volatile /run directory inside c.lock().
    backup=Path("/var/lib/tethys-search")/("replace-"+time.strftime("%Y%m%d-%H%M%S")+"-"+revision[:10])
    backup.mkdir(mode=0o700)
    for p,data in old.items():
        dest=backup/("cfg-"+p.parent.name+"-"+p.name)
        dest.write_bytes(data);dest.chmod(0o600)
    stage=[];moved=[];stopped=False;started=False;fault_saved=False;changed=False;core_stopped=False
    try:
        # Prepare independent clean worktrees before stopping any service.
        for path in trees:
            target=Path(tempfile.mkdtemp(prefix=".tethys-replace-",dir="/opt"))
            target.rmdir()
            stage.append(target)
            cmd("git","-c","init.defaultBranch=main","clone","--quiet","--no-local","--no-hardlinks",SOURCE,target)
            git(target,"checkout","--detach",revision)
            git(target,"remote","set-url","origin",origin)
            os.chmod(target,0o755)
            for d,dirs,files in os.walk(target):
                os.chmod(d,0o755)
                for f in files:
                    p=Path(d)/f
                    if p.is_file():p.chmod(0o755 if p.stat().st_mode&0o111 else 0o644)
            if git(target,"status","--porcelain","--untracked-files=all"):
                raise RuntimeError("Replacement checkout is not clean")
        # No new traffic, then acquire the shared existing C005 lock.
        with c.lock():
            verify_idle(c)
            stopped=True
            system("stop",*SOCKETS)
            system("stop",*SERVICES)
            verify_idle(c)
            # Restore the entire SearXNG filesystem from the canonical
            # pinned image. No docker exec patch or old bind-mounted UI.
            print("Recreating clean Standard SearXNG core...",flush=True)
            core_compose("stop","core")
            core_stopped=True
            install_core_config(backup,clean_settings)
            core_compose("up","-d","--force-recreate","--no-deps","core")
            wait_core(c)
            new=config_for(revision,c,old)
            temp=backup/"nginx.candidate"
            temp.write_bytes(new[NGINX])
            cmd("/usr/sbin/nginx","-t","-c",temp)
            if FAULT.exists():
                shutil.copy2(FAULT,backup/"backend-fault")
                FAULT.unlink();fault_saved=True
            for path,target in zip(trees,stage):
                saved=backup/path.name
                # /var may be on another filesystem; move supports both.
                shutil.move(str(path),str(saved));moved.append((path,saved))
                os.rename(target,path)
            changed=True
            for path,data in new.items():write(path,data,metadata[path])
        system("kill","--kill-whom=main","--signal=HUP",INGRESS)
        started=True;system("start",*SOCKETS)
        for s in SOCKETS:system("is-active","--quiet",s)
        system("is-active","--quiet",INGRESS)
        print(f"REPLACED {revision} (clean SearXNG core + gateway/transport)\nBackup: {backup}\nNo upstream provider tests were run.")
    except BaseException:
        if started:system("stop",*SOCKETS,*SERVICES)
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
        if changed:
            for path,data in old.items():write(path,data,metadata[path])
            system("kill","--kill-whom=main","--signal=HUP",INGRESS)
        if fault_saved and not FAULT.exists():shutil.copy2(backup/"backend-fault",FAULT)
        if stopped:system("start",*SOCKETS)
        print(f"Replacement failed; retained backup: {backup}",file=sys.stderr)
        raise
    finally:
        for path in stage:
            if path.exists():shutil.rmtree(path)
def main():
    if os.geteuid()!=0:raise SystemExit("Run as root")
    # Prevent parallel replacements; no external provider probe or checkpoint
    # approval is required to deploy.
    import fcntl
    os.umask(0o022)
    with open("/run/tethys-search-replace.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        replacement()
if __name__=="__main__":main()

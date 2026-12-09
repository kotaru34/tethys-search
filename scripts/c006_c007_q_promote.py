#!/usr/bin/env python3
"""Reviewed Standard + C008 quality migration. Existing services only.
Run from the root-owned /opt/tethys-search-q checkout after its live trial.
No change to the C005 checkout, C004 workers, ingress, remote bridge, secrets,
ports, accounts or firewall. A short Standard/C008 maintenance window.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess as sp
import sys
import time
import tempfile
import traceback
import re

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
sys.path.append(str(ROOT/"tests"))
import c006_c007_q_batch as batch
from tethys_quality.policy import production_settings,POOLS
from tethys_quality.measure import target_rank,CASES
from tethys_quality.video import FIRST

LOCAL=Path("/opt/tethys-search-evidence")
OLD="1fba66fedc54a082f3b7ff4c7cbb0ac10f2758f7"
REMOTE=Path("/opt/tethys-search-transport")
REMOTE_REV="317d8e3afda30cc84d63066b1d4da2f4bd2940d7"
CONFIG=Path("/etc/tethys-c008/local.json")
MANIFEST=CONFIG.with_name("installed.json")
PREVIOUS=Path("/var/lib/tethys-search/acceptance/C008Q4-state")
TRIAL_REV="a48674058c5e45235b7793d2bb4eda655420efb0"
BACKUP=PREVIOUS.with_name("C008Q4-retry-state")
FAULT=Path("/run/tethys-c008-backend-fault")
TRIAL=BACKUP/"trial.json"
GATEWAY="tethys-c008-gateway"
BACKEND="tethys-c008-backend"
SOCKETS=[BACKEND+".socket",GATEWAY+".socket"]
SERVICES=[GATEWAY+".service",BACKEND+".service"]
INGRESS=Path("/etc/tethys-search/ingress/nginx.conf")
REMOTE_CONF=Path("/etc/tethys-c008-remote")

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(row):
    return (json.dumps(row,ensure_ascii=True,sort_keys=True,separators=(",",":"))+"\n").encode()

def read_regular(path,limit=1048576):
    st=path.lstat()
    require(stat.S_ISREG(st.st_mode) and not st.st_mode&0o022 and st.st_size<=limit,"unsafe_state")
    return path.read_bytes()

def atomic(path,data,*,mode=None,uid=None,gid=None):
    if path.exists():
        st=path.lstat()
        require(stat.S_ISREG(st.st_mode),"unsafe_state")
        mode=stat.S_IMODE(st.st_mode) if mode is None else mode
        uid=st.st_uid if uid is None else uid
        gid=st.st_gid if gid is None else gid
    fd,tmp=tempfile.mkstemp(prefix=".q10-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchown(f.fileno(),0 if uid is None else uid,0 if gid is None else gid)
            os.fchmod(f.fileno(),0o600 if mode is None else mode)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
        d=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def clean_repo(path,revision):
    for p in (path,path/".git",path/"src",path/"scripts"):
        batch.operator.trusted(p,True)
    require(batch.operator.git(path,"rev-parse","HEAD")==revision,"installed_revision")
    require(not batch.operator.git(path,"status","--porcelain","--untracked-files=all"),"checkout_dirty")

def source_access(path):
    """Only tracked source files and their ancestors; no secret/config chmod.
    Git records executable bits, not read/traverse permission. Restore
    root-owned code to readable, non-writable-by-others after umask 077.
    """
    raw=sp.check_output(["git","-C",str(path),"ls-files","-z","--","src"],timeout=20)
    dirs={path,path/"src"}
    for name in raw.decode("utf-8").split("\0"):
        if not name:
            continue
        rel=Path(name)
        require(not rel.is_absolute() and rel.parts[0]=="src" and ".." not in rel.parts,"source_inventory")
        f=path/rel
        for parent in f.parents:
            if parent==path:
                break
            dirs.add(parent)
        # lstat every ancestor before following it to the file.
        for parent in reversed([p for p in f.parents if p==path or path in p.parents]):
            batch.operator.trusted(parent,True)
        batch.operator.trusted(f,False)
        os.chmod(f,stat.S_IMODE(f.stat().st_mode)|0o444)
    for p in sorted(dirs,key=lambda p:len(p.parts)):
        batch.operator.trusted(p,True)
        os.chmod(p,stat.S_IMODE(p.stat().st_mode)|0o555)

def checkout(path,revision):
    p=sp.run(["git","-C",str(path),"checkout","--detach",revision],
             stdout=sp.PIPE,stderr=sp.PIPE,timeout=60,umask=0o022)
    require(p.returncode==0,"checkout_failed")
    clean_repo(path,revision)
    source_access(path)

def import_check(path):
    # Read-only imports in real service identities before socket activation.
    code="import sys; sys.path.insert(0,sys.argv[1]); import tethys_evidence.gateway_service, tethys_evidence.gateway_local"
    results={}
    for role in ("gateway","model","consent"):
        p=sp.run(["/usr/sbin/runuser","-u","tethys-c008-"+role,"--","/usr/bin/python3","-I","-B","-c",code,str(path/"src")],
                 stdout=sp.PIPE,stderr=sp.PIPE,timeout=20)
        results[role]=p.returncode==0
    return results

def cached_trial(c,revision,meta,old,cfg,manifest):
    # Reuse only the accepted root-owned local receipt from the immediately
    # preceding attempt, against byte-identical restored baseline and
    # identical search implementation. No external traffic or new upload.
    prior,pc,pm=state(PREVIOUS)
    require(prior["new_revision"]==TRIAL_REV,"cached_revision")
    require(pc==cfg and pm==manifest and read_regular(PREVIOUS/"settings.before")==old,"cached_baseline")
    for key in ("old_revision","original_sha","secret_sha","ingress_sha","tcp","settings_mode","settings_uid","settings_gid"):
        require(prior[key]==meta[key],"cached_baseline")
    changes=batch.operator.git(ROOT,"diff","--name-only",TRIAL_REV,revision).splitlines()
    permitted={"scripts/c006_c007_q_promote.py","scripts/c006_c007_gateway_install.py",
               "scripts/c006_c007_remote_install.py","CHECKPOINT.md","docs/q10-promotion.md",".github/workflows/q01-q08.yml"}
    require(all(p in permitted or p.startswith("tests/evidence/test_q_") or p.startswith("docs/acceptance/") for p in changes),"cached_code_changed")
    trial=json.loads(read_regular(PREVIOUS/"trial.json"))
    validate_trial(trial,TRIAL_REV)
    from tethys_quality.video import recommend_pool
    pool=recommend_pool(trial["probes"].get("video",{}))
    require(pool==prior.get("video_pool") and sha(canonical(production_settings(pool)))==prior["candidate_sha"],"cached_policy_changed")
    return trial

def validate_trial(r,revision):
    require(r.get("revision")==revision and r.get("status")=="candidate_batch_completed_review_required","trial_not_accepted")
    checks=r.get("checks",{})
    required={"browser_no_unexpected_engines","c005_before","c005_after","same_standard_exit",
              "standard_unchanged","tcp_listeners_unchanged","trial_removed","no_guard_retained","private_api_denied"}
    require(required<=set(checks) and all(v is True for v in checks.values()),"trial_infrastructure")
    p=r["probes"]
    browser=p["browser"]["checks"]
    require(all(browser.get(k) is True for k in ("native_pool_parity","browser_home","browser_search_html","experiments_opt_in","search_categories_present")),"trial_browser")
    q=p["quality"]["candidate"]
    for k in ("frr","pve","german","ukrainian","git_exact","wiki"):
        require(q[k]["native_target_rank"] is not None and q[k]["native_target_rank"]<=3,"trial_quality")
    for e in ("google cse","google cse images"):
        v=p["quality"]["providers"][e]
        require(v["status"] in ("ok","partial") and e in v["engines_returned"] and v["results"]>0,"trial_cse")
    require(p["api"]["status"] in ("ok","partial") and p["api"]["returned_count"]>0,"trial_api")
    # Optional video/Lens provider outcomes never gate proven text/image
    # improvements; their output remains a separate quality review.
    return True

def system(*args,timeout=60):
    return batch.out("systemctl",*args,timeout=timeout)

def idle(c):
    require(not c.guard_exists() and not FAULT.exists(),"operator_busy_or_fault")
    for role,a in c.account_state().items():
        require(not c.account_processes(a["uid"]),"operator_busy_or_fault")

def pause(c):
    idle(c)
    system("stop",GATEWAY+".socket")
    system("stop",GATEWAY+".service")
    # A previous accepted request may finish independently of the gateway.
    deadline=time.monotonic()+330
    while FAULT.exists() and time.monotonic()<deadline:
        time.sleep(1)
    idle(c)
    system("stop",BACKEND+".socket",BACKEND+".service")
    idle(c)

def resume():
    system("start",*SOCKETS)

def snapshot(c,revision):
    clean_repo(LOCAL,OLD)
    clean_repo(REMOTE,REMOTE_REV)
    settings=c.base.STATE/"core-config/settings.yml"
    sys.path.insert(0,str(c.base.ROOT/"scripts"))
    import c003_config
    expected=c003_config.settings_candidate((c.base.DEPLOY/"settings.wikidata.yml.example").read_text()).encode()
    original=read_regular(settings)
    require(original==expected,"standard_settings_drift")
    cfg=read_regular(CONFIG,4096)
    manifest=read_regular(MANIFEST,8192)
    a,b=json.loads(cfg),json.loads(manifest)
    require(a["revision"]==b["revision"]==OLD and b["config_sha256"]==sha(cfg),"local_manifest")
    require(set(b["units"])==set(SOCKETS+SERVICES),"local_manifest")
    for name,digest in b["units"].items():
        require(sha(read_regular(Path("/etc/systemd/system")/name,65536))==digest,"local_unit_drift")
    for p in (CONFIG,MANIFEST):
        require(p.stat().st_uid==0,"local_manifest")
    require(batch.verify_c005(),"c005_before")
    idle(c)
    st=settings.stat()
    return {"old_revision":OLD,"new_revision":revision,"settings_mode":stat.S_IMODE(st.st_mode),
            "settings_uid":st.st_uid,"settings_gid":st.st_gid,"original_sha":sha(original),
            "candidate_sha":sha(canonical(production_settings())),
            "secret_sha":sha(read_regular(c.base.STATE/"secret.env")),
            "ingress_sha":sha(read_regular(INGRESS)),
            "tcp":batch.listeners()},original,cfg,manifest

def restart_core(c):
    c.base.compose("restart","core",timeout=90)
    c.base.smoke.ready()
    c.base.inspect_core()

def save_state(meta,original,cfg,manifest,trial):
    require(not BACKUP.exists() and not BACKUP.is_symlink(),"migration_state_exists")
    BACKUP.mkdir(mode=0o700)
    for name,data in (("settings.before",original),("local.before",cfg),("manifest.before",manifest),
                      ("metadata.json",canonical(meta)),("trial.json",canonical(trial))):
        atomic(BACKUP/name,data,mode=0o600,uid=0,gid=0)

def state(path=BACKUP):
    batch.operator.trusted(path,True)
    require(stat.S_IMODE(path.stat().st_mode)==0o700,"unsafe_state")
    meta=json.loads(read_regular(path/"metadata.json"))
    require(meta["old_revision"]==OLD and sha(read_regular(path/"settings.before"))==meta["original_sha"],"backup_mismatch")
    cfg=read_regular(path/"local.before")
    manifest=read_regular(path/"manifest.before")
    require(json.loads(cfg)["revision"]==OLD and json.loads(manifest)["config_sha256"]==sha(cfg),"backup_mismatch")
    return meta,cfg,manifest

def unchanged(c,meta):
    require(sha(read_regular(c.base.STATE/"secret.env"))==meta["secret_sha"],"secret_changed")
    require(sha(read_regular(INGRESS))==meta["ingress_sha"],"ingress_changed")
    require(batch.listeners()==meta["tcp"],"tcp_changed")
    clean_repo(REMOTE,REMOTE_REV)

def configure(c,revision,meta,cfg,manifest,report):
    # Local git transfer only. No new remote credentials or network path.
    batch.out("git","-C",str(LOCAL),"fetch","--no-tags",str(ROOT),revision,timeout=60)
    checkout(LOCAL,revision)
    report["source_imports"]=import_check(LOCAL)
    require(all(report["source_imports"].values()),"service_import_failed")
    new_cfg=canonical(json.loads(cfg)|{"revision":revision})
    new_manifest=canonical(json.loads(manifest)|{"revision":revision,"config_sha256":sha(new_cfg)})
    atomic(CONFIG,new_cfg)
    atomic(MANIFEST,new_manifest)
    settings=c.base.STATE/"core-config/settings.yml"
    candidate=canonical(production_settings(meta.get("video_pool",[])))
    require(sha(candidate)==meta["candidate_sha"],"candidate_settings_mismatch")
    atomic(settings,candidate,mode=meta["settings_mode"],uid=meta["settings_uid"],gid=meta["settings_gid"])
    restart_core(c)

def restore(c,meta,cfg,manifest):
    # Refuse unrelated drift, do not erase a retained C005/backend fault.
    current=batch.operator.git(LOCAL,"rev-parse","HEAD")
    require(current in (OLD,meta["new_revision"]),"unexpected_local_revision")
    clean_repo(LOCAL,current)
    settings=c.base.STATE/"core-config/settings.yml"
    require(sha(read_regular(settings)) in (meta["original_sha"],meta["candidate_sha"]),"settings_drift")
    expected_cfg=canonical(json.loads(cfg)|{"revision":meta["new_revision"]})
    expected_manifest=canonical(json.loads(manifest)|{"revision":meta["new_revision"],"config_sha256":sha(expected_cfg)})
    require(read_regular(CONFIG) in (cfg,expected_cfg) and read_regular(MANIFEST) in (manifest,expected_manifest),"local_manifest_drift")
    pause(c)
    with c.lock():
        idle(c)
        checkout(LOCAL,OLD)
        require(all(import_check(LOCAL).values()),"rollback_service_import_failed")
        atomic(CONFIG,cfg)
        atomic(MANIFEST,manifest)
        atomic(settings,read_regular(BACKUP/"settings.before"),mode=meta["settings_mode"],uid=meta["settings_uid"],gid=meta["settings_gid"])
        restart_core(c)
    resume()
    require(batch.verify_c005(),"rollback_c005")
    unchanged(c,meta)
    clean_repo(LOCAL,OLD)
    # Verify restored service imports as well as C005. No public traffic.
    import c006_c007_gateway_install as local
    local.load_install(OLD)
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"private","query":"fixture"},"rollback_"+os.urandom(5).hex())
    require(r.get("status")=="blocked","rollback_gateway_failed")

def probe(c,revision,meta,report):
    # Reuse the already implemented local gateway acceptance, not another
    # service. All callers go through the existing sockets.
    import c006_c007_gateway_install as local
    report["acceptance_step"]="local_manifest"
    cfg,_=local.load_install(revision)
    report["checks"]={"local":{},"remote":{}}
    report["probes"]={"local":{},"remote":{}}
    checks,probes=report["checks"]["local"],report["probes"]["local"]
    report["acceptance_step"]="local_gateway"
    local.probe(cfg,checks=checks,probes=probes)
    require(all(checks.values()),"local_gateway_probe")
    require(probes["standard"]["results"]>0,"standard_search_empty")
    require(probes["wiki_lookup_no_fetch"]["status"]=="ok","lookup_empty")
    require(probes["fetch"]["status"]=="ok","fetch_failed")
    report["acceptance_step"]="new_api"
    user="q10_language_"+os.urandom(6).hex()
    row={"operation":"search","profile":"standard","category":"tech","language":"en","query":"FRRouting BGP","max_results":5}
    r=local.client(local.MODEL,"execute",row,user)
    probes["new_api"]={"status":r.get("status"),"error":r.get("error"),"results":len(r.get("results",[])),"language":r.get("language"),"ranking":r.get("ranking"),"engines":sorted({e for x in r.get("results",[]) for e in x.get("engines",[])})}
    require(r.get("ranking")=="shared_q10" and r.get("language")=="en" and len(r.get("results",[]))>0,"new_api_failed")
    report["acceptance_step"]="video_api"
    r=local.client(local.MODEL,"execute",row|{"category":"video","query":"FRRouting BGP tutorial"},user+"_video")
    probes["video"]={"status":r.get("status"),"results":len(r.get("results",[])),"page_references":len(r.get("video_page_references",[])),"engines":sorted({e for x in r.get("results",[]) for e in x.get("engines",[])})}
    # Reuse existing TLS smoke through the already installed remote ingress.
    # No credential output or network-policy mutation.
    report["acceptance_step"]="remote_tls"
    import c006_c007_remote_install as remote
    remote.ROOT=REMOTE
    p=json.loads(read_regular(INGRESS.with_name("operator.json"),8192))
    values=(p["bind"],p["edge"],p["family"],p["ai_source"])
    passwords={role:read_regular(REMOTE_CONF/(role+".secret"),128).decode().strip() for role in ("model","consent")}
    rc,rp=report["checks"]["remote"],report["probes"]["remote"]
    remote.tls_probe(values,passwords,checks=rc,probes=rp)
    require(all(rc.values()) and rp["search"]["results"]>0,"remote_gateway_probe")
    report["acceptance_step"]="postflight"
    require(batch.verify_c005(),"c005_after")
    unchanged(c,meta)
    require(not FAULT.exists() and not c.guard_exists(),"operator_fault")
    return report["checks"],report["probes"]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("trial_apply","retry_apply","rollback"))
    parser.add_argument("--revision",required=True)
    parser.add_argument("--public-lens",action="store_true")
    args=parser.parse_args()
    report={"checkpoint":"C008Q4","revision":args.revision,"status":"promotion_failed"}
    c=None
    started=False
    paused=False
    stage="preflight"
    try:
        os.umask(0o077)
        c=batch.trusted_candidate(args.revision)
        if args.action=="rollback":
            meta,cfg,manifest=state()
            require(meta["new_revision"]==args.revision,"revision_mismatch")
            restore(c,meta,cfg,manifest)
            report["status"]="rolled_back"
            atomic(BACKUP/"rollback.json",canonical(report),mode=0o600,uid=0,gid=0)
        else:
            require(not BACKUP.exists(),"migration_state_exists")
            meta,old,cfg,manifest=snapshot(c,args.revision)
            stage="trial"
            if args.action=="retry_apply":
                require(not args.public_lens,"retry_no_upload")
                trial=cached_trial(c,args.revision,meta,old,cfg,manifest)
                report["cached_trial"]={"revision":trial["revision"],"checks":trial["checks"],"status":trial["status"]}
            else:
                command=[sys.executable,"-B",str(ROOT/"scripts/c006_c007_q_batch.py"),"--revision",args.revision]
                if args.public_lens:
                    command.append("--public-lens")
                p=sp.run(command,capture_output=True,timeout=1200)
                trial=json.loads(p.stdout)
                report["trial"]=trial
                require(p.returncode==0 and validate_trial(trial,args.revision),"trial_not_accepted")
            from tethys_quality.video import recommend_pool
            meta["video_pool"]=recommend_pool(trial["probes"].get("video",{}))
            meta["candidate_sha"]=sha(canonical(production_settings(meta["video_pool"])))
            report["video_pool"]=["youtube",*meta["video_pool"]]
            stage="backup"
            save_state(meta,old,cfg,manifest,trial)
            stage="maintenance"
            paused=True
            pause(c)
            with c.lock():
                idle(c)
                unchanged(c,meta)
                require(sha(read_regular(c.base.STATE/"core-config/settings.yml"))==meta["original_sha"],"settings_drift")
                started=True
                configure(c,args.revision,meta,cfg,manifest,report)
            resume()
            paused=False
            stage="acceptance"
            checks,probes=probe(c,args.revision,meta,report)
            report["checks"]=checks
            report["probes"]=probes
            report["status"]="standard_quality_promoted_optional_providers_review_pending"
            atomic(BACKUP/"result.json",canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report["status"]="promotion_failed"
        report["failed_stage"]=stage
        report["error_type"]=type(exc).__name__
        report["error"]="promotion_stage_failed"
        # Fixed code-shaped RuntimeError strings only, plus code locations;
        # never subprocess stderr, URLs, credentials or arbitrary exception text.
        if isinstance(exc,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        report["error_frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-5:]]
        if started and c is not None:
            try:
                meta,cfg,manifest=state()
                restore(c,meta,cfg,manifest)
                report["rollback"]="restored"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
                if isinstance(rb,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(rb)):
                    report["rollback_error"]=str(rb)
        elif paused:
            try:
                resume()
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"
    if BACKUP.exists() and report["status"]=="promotion_failed" and (started or paused):
        try:
            atomic(BACKUP/"failure.json",canonical(report),mode=0o600,uid=0,gid=0)
        except OSError:
            report["failure_receipt_saved"]=False
    print(json.dumps(report,ensure_ascii=False,sort_keys=True),flush=True)
    return 0 if report["status"] in ("standard_quality_promoted_optional_providers_review_pending","rolled_back") else 1

if __name__=="__main__":
    sys.exit(main())

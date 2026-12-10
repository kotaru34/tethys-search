#!/usr/bin/env python3
"""Selected-category disposable trial and guarded Standard promotion.
No new services, ports, credentials, egress policies or C005 revision.
"""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import sys
import tempfile
import traceback
import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
import c006_c007_q_batch as batch
import c006_c007_gateway_install as local
from tethys_quality.policy import EXTENDED_POOLS,production_settings,extended_production_settings,installed_video_pool,extended_memberships
from tethys_quality.api import execute

OLD="2509ec1787a7e2960463b2c19bc83e3a32815359"
BACKUP=Path("/var/lib/tethys-search/acceptance/C008Q17-state")
TRIAL=BACKUP.with_name("C008Q17-trial.json")
QUERIES={"science":("BGP route leak detection","en"),"news":("Bundesnetzagentur Glasfaser Ausbau","de"),
         "packages":("tokio","en"),"community":("FreeBSD networking","en")}
POST_QUERIES={"science":("randomized controlled trial sleep restriction cognitive performance","en"),
              "news":("Україна відновлення енергетичної інфраструктури","uk"),
              "packages":("symfony console","en"),"community":("Proxmox ZFS storage performance","en")}

def settings_path(c):
    return c.base.STATE/"core-config/settings.yml"

def config_transition(data):
    old=json.loads(data)
    extras=installed_video_pool(old)[1:]
    p.require(old==production_settings(extras),"baseline_settings_drift")
    return p.canonical(extended_production_settings(extras)),extras

def trial_config(extras,secret):
    cfg=extended_production_settings(extras)
    cfg["server"].update(secret_key=secret,bind_address="127.0.0.1",port=8080)
    cfg["general"]["instance_name"]="Tethys Search Quality Trial"
    return cfg

def category_checks(search,queries,report):
    checks=report.setdefault("checks",{})
    probes=report.setdefault("categories",{})
    for cat,(query,lang) in queries.items():
        row={"operation":"search","profile":"standard","category":cat,"query":query,"language":lang,"max_results":5}
        r=search(row)
        names=sorted({e for x in r.get("results",[]) for e in x.get("engines",[])})
        probes[cat]={"status":r.get("status"),"error":r.get("error"),"results":len(r.get("results",[])),
                     "engines":names,"blocked_engines":r.get("blocked_engines",[]),"ranking":r.get("ranking")}
        checks["category_"+cat]=(r.get("status") in ("ok","partial") and r.get("category")==cat
             and bool(r.get("results")) and bool(names) and set(names)<=set(EXTENDED_POOLS[cat])
             and r.get("foreign_rows")==0 and r.get("ranking")=="shared_q10")

def trial(c,revision,report):
    p.clean_repo(p.LOCAL,OLD)
    p.clean_repo(p.REMOTE,p.REMOTE_REV)
    p.idle(c)
    local.load_install(OLD)
    data=p.read_regular(settings_path(c))
    new,extras=config_transition(data)
    inv=m.invariants(c)
    cid=c.base.inspect_core()
    p.require(not os.path.lexists(TRIAL),"trial_receipt_exists")
    with tempfile.TemporaryDirectory(prefix="tethys-q17-",dir="/run") as tmp:
        Path(tmp).chmod(0o755)
        t=batch.Trial(c,tmp,lambda secret:trial_config(extras,secret))
        try:
            t.start()
            report["checks"]["same_standard_exit"]=c.c4rt.container_exit(cid)==c.c4rt.container_exit(t.name)
            p.require(report["checks"]["same_standard_exit"],"trial_exit_mismatch")
            code,mime,raw=t.request("/config",timeout=10)
            p.require(code==200 and mime=="application/json","trial_config")
            members=extended_memberships(json.loads(raw))
            report["memberships"]=members
            report["checks"]["browser_api_pool_parity"]=members=={k:sorted(v) for k,v in EXTENDED_POOLS.items()}
            p.require(report["checks"]["browser_api_pool_parity"],"category_memberships")
            category_checks(lambda row:execute(t.request,row),QUERIES,report)
        except (Exception,KeyboardInterrupt):
            report["trial_diagnostics"]=t.diagnostics()
            raise
        finally:
            report["checks"]["trial_removed"]=t.stop()
    report["checks"]["production_unchanged"]=m.invariants(c)==inv and batch.verify_c005()
    report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(report["checks"].values()),"trial_acceptance_failed")
    receipt={"revision":revision,"old":OLD,"candidate_sha":p.sha(new),"invariants":inv,"checks":report["checks"]}
    p.atomic(TRIAL,p.canonical(receipt),mode=0o600,uid=0,gid=0)
    report["status"]="trial_passed_production_unchanged"

def paths(c):
    return {"settings":settings_path(c),"config":p.CONFIG,"manifest":p.MANIFEST}

def transition(data,revision):
    new,extras=config_transition(data["settings"])
    cfg=json.loads(data["config"])
    mf=json.loads(data["manifest"])
    p.require(cfg["revision"]==mf["revision"]==OLD and mf["config_sha256"]==p.sha(data["config"]),"old_manifest")
    cfg=p.canonical(cfg|{"revision":revision})
    return {"settings":new,"config":cfg,"manifest":p.canonical(mf|{"revision":revision,"config_sha256":p.sha(cfg)})}

def save(c,revision):
    p.clean_repo(p.LOCAL,OLD)
    p.clean_repo(p.REMOTE,p.REMOTE_REV)
    p.idle(c)
    local.load_install(OLD)
    data={k:p.read_regular(v) for k,v in paths(c).items()}
    want=transition(data,revision)
    inv=m.invariants(c)
    batch.operator.trusted(TRIAL,False)
    receipt=json.loads(p.read_regular(TRIAL))
    p.require(receipt["revision"]==revision and receipt["old"]==OLD and all(receipt["checks"].values())
              and receipt["candidate_sha"]==p.sha(want["settings"]) and receipt["invariants"]==inv,"trial_receipt_mismatch")
    p.require(not os.path.lexists(BACKUP),"migration_state_exists")
    meta={"old":OLD,"new":revision,"invariants":inv,"hashes":{k:p.sha(v) for k,v in data.items()}}
    BACKUP.mkdir(mode=0o700)
    for k,v in data.items():
        p.atomic(BACKUP/(k+".before"),v,mode=0o600,uid=0,gid=0)
    p.atomic(BACKUP/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)
    return meta,data,want

def preserved(c,meta):
    inv=meta["invariants"]
    p.unchanged(c,{"secret_sha":inv["secret"],"ingress_sha":inv["ingress"],"tcp":inv["tcp"]})
    p.clean_repo(m.C005,m.NEW_C005)
    p.idle(c)

def verify_target(c,meta,want,revision):
    preserved(c,meta)
    p.require(m.invariants(c)==(meta["invariants"]|{"settings":p.sha(want["settings"])}),"unrelated_runtime_changed")
    p.require(batch.verify_c005(),"c005_after")
    p.clean_repo(p.LOCAL,revision)

def restore(c,revision):
    batch.operator.trusted(BACKUP,True)
    p.require(stat.S_IMODE(BACKUP.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(p.read_regular(BACKUP/"metadata.json"))
    p.require(meta["old"]==OLD and meta["new"]==revision,"backup_revision")
    data={k:p.read_regular(BACKUP/(k+".before")) for k in paths(c)}
    p.require({k:p.sha(v) for k,v in data.items()}==meta["hashes"],"backup_file_hashes")
    want=transition(data,revision)
    current=m.git(p.LOCAL,"rev-parse","HEAD")
    p.require(current in (OLD,revision),"unrelated_revision")
    p.clean_repo(p.LOCAL,current)
    preserved(c,meta)
    for k,path in paths(c).items():
        p.require(p.read_regular(path) in (data[k],want[k]),"manifest_drift")
    p.pause(c)
    with c.lock():
        preserved(c,meta)
        p.checkout(p.LOCAL,OLD)
        for k,path in paths(c).items():
            p.atomic(path,data[k])
        p.require(all(p.import_check(p.LOCAL).values()),"rollback_import_failed")
        p.restart_core(c)
    local.load_install(OLD)
    m.operator_gate({})
    p.resume()
    verify_target(c,meta,data,OLD)
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"private","query":"fixture"},"rollback_"+secrets.token_hex(6))
    p.require(r.get("status")=="blocked","rollback_gateway")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("trial","apply","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008Q17","revision":args.revision,"status":"candidate_failed","checks":{},"probes":{}}
    stage="preflight"
    c=None
    paused=mutated=False
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        m.revisions(args.revision)
        c=batch.trusted_candidate(args.revision)
        p.require(not m.git(batch.ROOT,"diff","--name-only",OLD,args.revision,"--","deploy/c008","deploy/fetch","deploy/searxng"),"unrelated_deploy_change")
        if args.action=="trial":
            stage="trial"
            trial(c,args.revision,report)
        elif args.action=="rollback":
            stage="rollback"
            restore(c,args.revision)
            report["status"]="rolled_back"
        else:
            stage="transfer"
            m.transfer_pins(p.LOCAL,batch.ROOT,m.NEW_C005,args.revision)
            stage="backup"
            meta,data,want=save(c,args.revision)
            stage="pause"
            paused=True
            p.pause(c)
            stage="switch"
            with c.lock():
                preserved(c,meta)
                mutated=True
                p.checkout(p.LOCAL,args.revision)
                p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
                for k,path in paths(c).items():
                    p.atomic(path,want[k])
                p.restart_core(c)
            local.load_install(args.revision)
            stage="operator_gate"
            m.operator_gate(report)
            p.resume()
            paused=False
            stage="existing_acceptance"
            m.live_probe(args.revision,report)
            stage="extended_acceptance"
            user="q17_"+secrets.token_hex(8)
            category_checks(lambda row:local.client(local.MODEL,"execute",row,user),POST_QUERIES,report)
            p.require(all(report["checks"].values()),"category_acceptance_failed")
            verify_target(c,meta,want,args.revision)
            report["status"]="extended_runtime_ready_native_update_pending"
            p.atomic(BACKUP/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        report["frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-4:]]
        if mutated and c is not None:
            try:
                restore(c,args.revision)
                report["rollback"]="restored"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
                if isinstance(rb,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(rb)):
                    report["rollback_error"]=str(rb)
        elif paused and not os.path.lexists(p.FAULT):
            try:
                p.idle(c)
                p.resume()
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"
    print(json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("trial_passed_production_unchanged","extended_runtime_ready_native_update_pending","rolled_back") else 1

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Evidence-only Q20 transaction. Preserve C005, core, transport and ingress.
Require read-only public trial receipt before switching production.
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
import traceback
import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
import c006_c007_q_batch as batch
import c006_c007_gateway_install as local
from tethys_quality.quick_trial import compare

OLD="d356dfec7e62673217afa64a026d9eaaff0e9150"
BACKUP=Path("/var/lib/tethys-search/acceptance/C008Q20-state")
PATHS={"config":p.CONFIG,"manifest":p.MANIFEST}
TRIAL=BACKUP.with_name("C008Q20-trial.json")
SUCCESS=("trial_passed_production_unchanged","lookup_runtime_ready_native_update_pending","rolled_back")

def exit_code(status):
    return 0 if status in SUCCESS else 1

def receipt_compatible(receipt,revision):
    return receipt["revision"]==revision

CASES=(
    ("character","Kirby Nintendo character appearance","standard","en",("nintendo.com","wikirby.com")),
    ("software","FreeBSD operating system","standard","en",("freebsd.org","en.wikipedia.org")),
    ("documentation","FRRouting BGP configuration","tech","en",("docs.frrouting.org",)),
    ("german","Ada Lovelace Mathematikerin","standard","de",("de.wikipedia.org","britannica.com")),
    ("ambiguous","Mercury","standard","en",()),
)

def switched(data,revision):
    cfg=json.loads(data["config"])
    manifest=json.loads(data["manifest"])
    p.require(cfg["revision"]==manifest["revision"]==OLD and manifest["config_sha256"]==p.sha(data["config"]),"old_manifest")
    new=p.canonical(cfg|{"revision":revision})
    return {"config":new,"manifest":p.canonical(manifest|{"revision":revision,"config_sha256":p.sha(new)})}

def save(c,revision):
    p.require(not os.path.lexists(BACKUP),"migration_state_exists")
    p.clean_repo(p.LOCAL,OLD)
    p.clean_repo(p.REMOTE,p.REMOTE_REV)
    m.verified_c005(m.NEW_C005)
    p.idle(c)
    local.load_install(OLD)
    data={name:p.read_regular(path) for name,path in PATHS.items()}
    meta={"old":OLD,"new":revision,"c005":m.NEW_C005,"invariants":m.invariants(c),"hashes":{k:p.sha(v) for k,v in data.items()}}
    BACKUP.mkdir(mode=0o700)
    for k,v in data.items():
        p.atomic(BACKUP/(k+".before"),v,mode=0o600,uid=0,gid=0)
    p.atomic(BACKUP/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)
    return meta,data

def load(revision):
    batch.operator.trusted(BACKUP,True)
    p.require(stat.S_IMODE(BACKUP.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(p.read_regular(BACKUP/"metadata.json"))
    p.require(meta["old"]==OLD and meta["new"]==revision and meta["c005"]==m.NEW_C005,"backup_revision")
    data={k:p.read_regular(BACKUP/(k+".before")) for k in PATHS}
    p.require({k:p.sha(v) for k,v in data.items()}==meta["hashes"],"backup_file_hashes")
    return meta,data

def stable(c,meta):
    m.preserve(c,meta)
    p.clean_repo(m.C005,m.NEW_C005)

def restore(c,revision):
    meta,data=load(revision)
    target=switched(data,revision)
    current=m.git(p.LOCAL,"rev-parse","HEAD")
    p.require(current in (OLD,revision),"unrelated_revision")
    p.clean_repo(p.LOCAL,current)
    stable(c,meta)
    for k,path in PATHS.items():
        p.require(p.read_regular(path) in (data[k],target[k]),"manifest_drift")
    p.pause(c)
    with c.lock():
        stable(c,meta)
        p.checkout(p.LOCAL,OLD)
        for k,path in PATHS.items():
            p.atomic(path,data[k])
        p.require(all(p.import_check(p.LOCAL).values()),"rollback_import_failed")
    local.load_install(OLD)
    m.operator_gate({})
    p.resume()
    stable(c,meta)
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"private","query":"fixture"},"rollback_"+secrets.token_hex(6))
    p.require(r.get("status")=="blocked","rollback_gateway")

def trial(c,revision,report):
    p.clean_repo(p.LOCAL,OLD)
    p.clean_repo(p.REMOTE,p.REMOTE_REV)
    p.idle(c)
    local.load_install(OLD)
    before=m.invariants(c)
    p.require(not os.path.lexists(TRIAL),"trial_receipt_exists")
    old_source=m.git(batch.ROOT,"show",OLD+":src/tethys_quality/quick.py")
    scope={"__name__":"tethys_quality.q19_baseline","__package__":"tethys_quality"}
    exec(compile(old_source,"q19_baseline.py","exec"),scope)
    report["probes"]["comparison"]=compare(batch.baseline_request,scope["summarize"],cases=CASES)
    probes=report["probes"]["comparison"]
    evaluated=[r for r in probes.values() if r.get("status") in ("ok","partial") and r.get("expected_rank_candidate")]
    report["checks"]["reference_targets"]=len(evaluated)>=2
    report["checks"]["no_target_regression"]=all(not r.get("expected_rank_baseline") or
        r.get("expected_rank_candidate") is not None and r["expected_rank_candidate"]<=r["expected_rank_baseline"]
        for r in probes.values() if r.get("expected_target"))
    report["checks"]["bounded_latency"]=bool(evaluated) and all(r["elapsed_ms"]<=4000 for r in evaluated)
    measured=[r for r in probes.values() if r.get("baseline_chars") and r.get("expected_target")]
    report["checks"]["compact_gain"]=bool(measured) and sum(r["candidate_chars"] for r in measured)<=.90*sum(r["baseline_chars"] for r in measured)
    report["checks"]["no_numeric_regression"]=all(not r.get("baseline_disagreement") or r.get("candidate_disagreement") for r in probes.values())
    ambiguity=probes.get("ambiguous",{})
    report["checks"]["ambiguity_preserved"]=ambiguity.get("baseline_status")!="ambiguous" or ambiguity.get("candidate_status")=="ambiguous"
    report["checks"]["production_unchanged"]=before==m.invariants(c)
    report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    report["checks"]["c005_after"]=batch.verify_c005()
    p.require(all(report["checks"].values()),"trial_acceptance_failed")
    p.atomic(TRIAL,p.canonical({"revision":revision,"invariants":before,"checks":report["checks"]}),mode=0o600,uid=0,gid=0)
    report["status"]="trial_passed_production_unchanged"

def acceptance(report):
    user="q20_"+secrets.token_hex(8)
    q={"operation":"quick_lookup","profile":"standard","query":"FreeBSD operating system","category":"standard","fetch_top":0,"max_results":5}
    def model(row):
        return local.client(local.MODEL,"execute",row,user,"lookup")
    first=model(q)
    p.require(first.get("status") in ("ok","partial","ambiguous") and bool(first.get("evidence")),"lookup_fixture_failed")
    second=model(q)
    checks=report["checks"]
    checks["lookup_cache_hit"]=second.get("cache_hit") is True
    checks["lookup_cache_same_evidence"]=first.get("evidence")==second.get("evidence") and first.get("status")==second.get("status")
    checks["lookup_cache_quota_preserved"]=first["budget"]["remaining"]==second["budget"]["remaining"]
    checks["lookup_cache_ttl"]=type(first.get("cache_remaining_seconds")) is int and 0<=second.get("cache_remaining_seconds",-1)<=first["cache_remaining_seconds"]<=120
    checks["source_roles"]=all(x.get("source_role") in ("reference","web","index") for x in first["evidence"])
    report["probes"]["lookup_cache"]={"initial_status":first["status"],"first_ms":first.get("lookup_ms"),"cache_hit":second.get("cache_hit"),"cache_remaining_seconds":second.get("cache_remaining_seconds"),"blocked_engines":first.get("blocked_engines",[])}
    p.require(all(checks.values()),"cache_acceptance_failed")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("trial","apply","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008Q20","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
    c=None
    paused=mutated=False
    stage="preflight"
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        m.revisions(args.revision)
        c=batch.trusted_candidate(args.revision)
        m.verified_c005(m.NEW_C005)
        p.require(not m.git(batch.ROOT,"diff","--name-only",OLD,args.revision,"--","deploy/c008","deploy/fetch","deploy/searxng"),"unrelated_deploy_change")
        if args.action=="trial":
            stage="trial"
            trial(c,args.revision,report)
        elif args.action=="rollback":
            restore(c,args.revision)
            report["status"]="rolled_back"
        else:
            p.clean_repo(p.LOCAL,OLD)
            p.require(not os.path.lexists(BACKUP),"migration_state_exists")
            batch.operator.trusted(TRIAL,False)
            receipt=json.loads(p.read_regular(TRIAL))
            p.require(receipt_compatible(receipt,args.revision) and all(receipt["checks"].values())
                      and receipt["invariants"]==m.invariants(c),"trial_receipt_mismatch")
            stage="transfer"
            m.transfer_pins(p.LOCAL,batch.ROOT,m.NEW_C005,args.revision)
            stage="backup"
            meta,data=save(c,args.revision)
            target=switched(data,args.revision)
            stage="pause"
            paused=True
            p.pause(c)
            stage="switch"
            with c.lock():
                stable(c,meta)
                mutated=True
                p.checkout(p.LOCAL,args.revision)
                p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
                for k,path in PATHS.items():
                    p.atomic(path,target[k])
            local.load_install(args.revision)
            stage="operator_gate"
            m.operator_gate(report)
            p.resume()
            paused=False
            stage="existing_acceptance"
            m.live_probe(args.revision,report)
            stage="lookup_cache_acceptance"
            acceptance(report)
            stable(c,meta)
            m.verified_c005(m.NEW_C005)
            report["status"]="lookup_runtime_ready_native_update_pending"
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
    return exit_code(report["status"])

if __name__=="__main__":
    sys.exit(main())

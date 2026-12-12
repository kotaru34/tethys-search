#!/usr/bin/env python3
"""Revision-only C006/C007 transaction using accepted product maintenance helpers.
Run from the separate reviewed candidate checkout, with users idle.
No SearXNG/nginx restart, configuration replacement, new provider upload,
credential transfer, C005 mutation or native registry change.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import sys
import traceback
import c006_c007_product_migrate as product
import c006_c007_q_quality_trial as trial
from c006_c007_product_migrate import m,p,batch,local,remote
from tethys_quality.quality_migration import OLD,FILES,MUTABLE,scope,transition,validate_known
from tethys_quality.product_migration import C005

OK=("inspection_ready","quality_runtime_ready","verified","rolled_back")
ROOT=batch.ROOT

def directory(revision):
    p.require(re.fullmatch(r"[a-f0-9]{40}",revision) is not None,"invalid_revision")
    return product.STATE/("C006C007Quality-"+revision[:12]+"-state")

def accepted():
    values,old_c003,_=product.baseline()
    prior=product.state_dir(OLD)
    meta,_,before=product.load(prior,OLD,values,old_c003)
    receipt=json.loads(remote.inspect.read(prior/"result.json",65536))
    p.require(receipt.get("revision")==OLD and receipt.get("status")=="product_runtime_ready_native_and_browser_review_pending","accepted_product_receipt")
    for key in ("checks","tls_checks"):
        checks=receipt.get(key,{})
        p.require(isinstance(checks,dict) and bool(checks) and all(v is True for v in checks.values()),"accepted_product_checks")
    return values,old_c003,before

def check_install(c,revision,values,old_c003,data,inv):
    p.clean_repo(p.LOCAL,revision)
    p.clean_repo(p.REMOTE,revision)
    p.clean_repo(m.C005,C005)
    p.require(product.read_files(c)==data,"installed_bytes_drift")
    p.require(product.invariants(c)==inv,"unrelated_runtime_changed")
    local.load_install(revision)
    remote.load_install(revision,old_c003,data["ingress"])
    product.asset_access()
    product.sockets_gate()
    product.core_settings_gate(data)
    m.verified_c005(C005)
    product.quiescent(c)

def save(path,revision,before,after,inv,comparison):
    p.require(not os.path.lexists(path),"migration_state_exists")
    batch.operator.trusted(product.STATE,True)
    path.mkdir(mode=0o700)
    for k in FILES:
        for label,data in (("before",before),("after",after)):
            p.atomic(path/(k+"."+label),data[k],mode=0o600,uid=0,gid=0)
    meta={"old":OLD,"new":revision,"c005":C005,"invariants":inv,
          "before":{k:p.sha(v) for k,v in before.items()},"after":{k:p.sha(v) for k,v in after.items()}}
    p.atomic(path/"comparison.json",p.canonical(comparison),mode=0o600,uid=0,gid=0)
    p.atomic(path/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)

def load(path,revision,accepted_bytes):
    batch.operator.trusted(path,True)
    p.require(stat.S_IMODE(path.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(remote.inspect.read(path/"metadata.json",65536))
    p.require(meta["old"]==OLD and meta["new"]==revision and meta["c005"]==C005,"backup_revision")
    sets=[]
    for label in ("before","after"):
        data={k:remote.inspect.read(path/(k+"."+label),65536) for k in FILES}
        p.require({k:p.sha(v) for k,v in data.items()}==meta[label],"backup_file_hashes")
        sets.append(data)
    before,after=sets
    p.require(before==accepted_bytes and after==transition(before,revision),"backup_transition")
    return meta["invariants"],before,after

def compare_live(c):
    # The same public response is evaluated by exact deployed and candidate
    # algorithms. No provider upload and no extra candidate request.
    source=m.git(ROOT,"show",OLD+":src/tethys_quality/quick.py")
    namespace={"__name__":"tethys_quality.product_baseline","__package__":"tethys_quality"}
    exec(compile(source,"product_baseline.py","exec"),namespace)
    probes=trial.compare(batch.baseline_request,namespace["summarize"],cases=trial.CASES,budget=4000)
    return {"probes":probes,"checks":trial.evaluate(probes)}

def switch(c,revision,before,after,inv):
    # Caller froze both existing socket groups and holds C005 lock.
    product.quiescent(c)
    product.verify_fixed(c,inv)
    validate_known(product.read_files(c),before,after)
    p.checkout(p.LOCAL,revision)
    p.checkout(p.REMOTE,revision)
    p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
    product.import_remote()
    product.asset_access()
    # Settings/ingress are validated but never rewritten.
    for k in MUTABLE:
        p.atomic(product.paths(c)[k],after[k])
    p.require(product.read_files(c)==after,"installed_bytes_drift")
    p.require(product.invariants(c)==inv,"unrelated_runtime_changed")

def lookup_gate(report):
    user="quality_"+secrets.token_hex(8)
    q={"operation":"quick_lookup","profile":"standard","category":"wiki","query":"FreeBSD","max_chars":4000,"max_results":5}
    def call():
        return local.client(local.MODEL,"execute",q,user,"fixture")
    r=call()
    checks=report["checks"]
    evidence=r.get("evidence",[])
    checks["lookup_fields"]=r.get("status") in ("ok","partial","ambiguous") and bool(evidence) and type(r.get("competing_contexts")) is bool and type(r.get("evidence_url_count")) is int and 1<=r["evidence_url_count"]<=len(evidence)
    p.require(checks["lookup_fields"],"lookup_quality_fields")
    report["probes"]["lookup"]={k:r[k] for k in ("status","search_status","lookup_ms","competing_contexts","evidence_url_count","cache_remaining_seconds") if k in r}
    if r.get("cache_remaining_seconds",0)>0:
        cached=call()
        checks["lookup_cache"]=cached.get("cache_hit") is True and cached.get("evidence")==evidence and cached.get("competing_contexts")==r["competing_contexts"] and cached.get("evidence_url_count")==r["evidence_url_count"]
        p.require(checks["lookup_cache"],"lookup_cache")
    else:
        report["probes"]["lookup"]["cache_check"]="not_applicable_no_cache"

def restore(c,revision,path,values,old_c003,accepted_bytes,report):
    inv,before,after=load(path,revision,accepted_bytes)
    for checkout in (p.LOCAL,p.REMOTE):
        head=m.git(checkout,"rev-parse","HEAD")
        p.require(head in (OLD,revision),"unrelated_revision")
        p.clean_repo(checkout,head)
    validate_known(product.read_files(c),before,after)
    p.require(product.invariants(c)==inv,"unrelated_runtime_changed")
    product.freeze(c)
    with c.lock():
        switch(c,OLD,after,before,inv)
    local.load_install(OLD)
    remote.load_install(OLD,old_c003,before["ingress"])
    m.operator_gate({})
    product.resume(c)
    rb={"checks":{}}
    product.static_gate(values,rb)
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"private","query":"fixture"},"rollback_"+secrets.token_hex(8))
    rb["checks"]["private_denied"]=r.get("status")=="blocked"
    p.require(all(rb["checks"].values()),"rollback_gateway")
    check_install(c,OLD,values,old_c003,before,inv)
    report["rollback_checks"]=rb["checks"]

def run(action,revision,report):
    c=None
    frozen=mutated=backed_up=False
    stage="preflight"
    path=directory(revision)
    try:
        m.revisions(revision)
        scope(m.git(ROOT,"diff","--name-only",OLD,revision).splitlines())
        c=batch.trusted_candidate(revision)
        values,old_c003,before=accepted()
        if action=="rollback":
            stage="rollback"
            restore(c,revision,path,values,old_c003,before,report)
            report["status"]="rolled_back"
            return
        if action=="verify":
            inv,_,after=load(path,revision,before)
            check_install(c,revision,values,old_c003,after,inv)
            product.static_gate(values,report)
            report["status"]="verified"
            return
        inv=product.invariants(c)
        check_install(c,OLD,values,old_c003,before,inv)
        after=transition(before,revision)
        report["checks"]["accepted_baseline"]=True
        report["checks"]["revision_only_transition"]=all(before[k]==after[k] for k in FILES if k not in MUTABLE)
        if action=="inspect":
            report["status"]="inspection_ready"
            return
        stage="comparison"
        comparison=compare_live(c)
        report["comparison"]=comparison
        check_install(c,OLD,values,old_c003,before,inv)
        p.require(all(comparison["checks"].values()),"quality_comparison_incomplete")
        stage="transfer"
        product.transfer(revision)
        stage="backup"
        save(path,revision,before,after,inv,comparison)
        backed_up=True
        stage="freeze"
        frozen=True
        product.freeze(c)
        stage="switch"
        with c.lock():
            p.require(product.read_files(c)==before,"state_snapshot_drift")
            mutated=True
            switch(c,revision,before,after,inv)
        stage="operator_gate"
        local.load_install(revision)
        remote.load_install(revision,old_c003,after["ingress"])
        m.operator_gate(report)
        product.resume(c)
        frozen=False
        stage="acceptance"
        product.static_gate(values,report)
        product.local_visual_gate(report)
        lookup_gate(report)
        rc,rp=remote.tls_probe(values,remote.credentials())
        report["tls_checks"],report["tls_probes"]=rc,rp
        report["checks"]["tls_acceptance"]=bool(rc) and all(v is True for v in rc.values())
        report["checks"]["remote_isolation"]=remote.services_ok()
        report["checks"]["local_isolation"]=local.service_check(local.load_install(revision)[0])
        p.require(all(report["checks"].values()),"quality_acceptance_failed")
        stage="postflight"
        check_install(c,revision,values,old_c003,after,inv)
        report["checks"]["unchanged_runtime"]=True
        report["status"]="quality_runtime_ready"
        p.atomic(path/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status="migration_failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        report["frames"]=[{"file":Path(x.filename).name,"function":x.name,"line":x.lineno} for x in traceback.extract_tb(exc.__traceback__)[-4:]]
        if mutated:
            try:
                restore(c,revision,path,values,old_c003,before,report)
                report["rollback"]="restored"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
                if isinstance(rb,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(rb)):
                    report["rollback_error"]=str(rb)
        elif frozen and c is not None and not os.path.lexists(p.FAULT):
            try:
                product.resume(c)
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"
        if backed_up:
            try:
                failure=path/"failure.json"
                p.require(not os.path.lexists(failure),"failure_receipt_exists")
                p.atomic(failure,p.canonical(report),mode=0o600,uid=0,gid=0)
            except Exception:
                report["failure_receipt_written"]=False

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("inspect","apply","verify","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C006C007Quality","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        # Same maintenance lock as the accepted product migration.
        fd=os.open(product.LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(args.action,args.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,ensure_ascii=True,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in OK else 1

if __name__=="__main__":
    sys.exit(main())

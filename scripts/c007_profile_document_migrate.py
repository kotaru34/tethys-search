#!/usr/bin/env python3
"""Revision-only C007 document lookup activation from accepted C004 workers."""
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
import time
import c004_profile_workers_migrate as workers
import c005_profile_fetch_migrate as fetch
import c004_profile_quality_migrate as quality
import c006_c007_product_migrate as product
from c006_c007_product_migrate import p,m,batch,local,remote
from tethys_quality.profile_lookup_migration import OLD,transition
from tethys_quality.profile_worker_migration import rebind
from tethys_quality.profile_fetch_migration import C005_NEW
from tethys_quality.profile_search import seal_matches
from tethys_quality.product_migration import FILES,validate_known_state

ROOT=batch.ROOT
REQUIRED={"accepted_baseline","family_anonymous_denied","family_cross_origin_denied","local_service_isolation",
    "native_proxy_paths_denied","network_preserved","no_guard_fault","private_image_contract","private_packages_contract",
    "private_video_contract","seal_current","tor_image_contract","tor_packages_contract","tor_video_contract"}
RUNTIME={"src/tethys_quality/profile_search.py","src/tethys_quality/profile_document_lookup.py",
    "src/tethys_quality/profile_lookup_migration.py","src/tethys_evidence/gateway_backend.py",
    "src/tethys_evidence/gateway_dispatch.py","src/tethys_remote/search_web.py",
    "scripts/c006_c007.py","scripts/c007_profile_document_migrate.py","scripts/build_owui_tool.py",
    "deploy/open-webui/native_adapter.py","deploy/open-webui/registry_check.py",
    "deploy/open-webui/profile_smoke.py","deploy/open-webui/product_check.py"}

def directory(rev):
    p.require(re.fullmatch(r"[a-f0-9]{40}",rev) is not None,"invalid_revision")
    return product.STATE/("C007ProfileDocument-"+rev[:12]+"-state")

def revisions(rev):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.clean_repo(ROOT,rev)
    p.source_access(ROOT)
    p.require(not m.git(ROOT,"diff","--name-only",C005_NEW,rev,"--",*m.PARITY),"c005_source_parity")
    changes=set(m.git(ROOT,"diff","--name-only",OLD,rev).splitlines())
    p.require("scripts/c007_profile_document_migrate.py" in changes and all(x in RUNTIME or x in ("README.md","CHECKPOINT.md") or x.startswith(("docs/","tests/",".github/workflows/")) for x in changes),"profile_document_scope")
    p.clean_repo(m.C005,C005_NEW)

def accepted(c):
    values,old_c003,inv,older,receipt=workers.accepted(c)
    path=workers.directory(OLD)
    meta,original,candidate=workers.load(path,OLD,older,receipt,inv,c)
    r=json.loads(remote.inspect.read(path/"result.json",65536))
    checks=r.get("checks",{})
    p.require(r.get("revision")==OLD and r.get("status") in ("profile_workers_ready","profile_workers_ready_provider_review") and set(checks)==REQUIRED and all(v is True for v in checks.values()),"accepted_worker_receipt")
    journal=json.loads(remote.inspect.read(path/"candidate.json",65536))
    p.require(set(journal)=={"revision","seal"} and journal["revision"]==OLD,"worker_rebind_journal")
    before=rebind(older,OLD,journal["seal"])
    p.require(workers.read_workers(c)==candidate and workers.fixed(c)==meta["fixed"] and workers.network(c)==meta["network"],"worker_runtime_drift")
    return values,old_c003,inv,before,receipt,meta,candidate

def save(path,rev,before,after,inv):
    p.require(not os.path.lexists(path),"migration_state_exists")
    batch.operator.trusted(product.STATE,True)
    path.mkdir(mode=0o700)
    for k in FILES:
        for label,data in (("before",before),("after",after)):
            p.atomic(path/(k+"."+label),data[k],mode=0o600,uid=0,gid=0)
    meta={"old":OLD,"new":rev,"invariants":inv,"before":{k:p.sha(v) for k,v in before.items()},
          "after":{k:p.sha(v) for k,v in after.items()}}
    p.atomic(path/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)

def load(path,rev,baseline,inv):
    batch.operator.trusted(path,True)
    p.require(stat.S_IMODE(path.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(remote.inspect.read(path/"metadata.json",65536))
    p.require(meta["old"]==OLD and meta["new"]==rev and meta["invariants"]==inv,"backup_revision")
    sets=[]
    for label in ("before","after"):
        data={k:remote.inspect.read(path/(k+"."+label),65536) for k in FILES}
        p.require({k:p.sha(v) for k,v in data.items()}==meta[label],"backup_file_hashes")
        sets.append(data)
    before,after=sets
    p.require(before==baseline and after==transition(before,rev),"backup_transition")
    return before,after

def switch(c,rev,a,b,inv,receipt):
    product.quiescent(c)
    p.require(product.invariants(c)==inv and fetch.read_receipt(c)==receipt,"unrelated_runtime_changed")
    validate_known_state(product.read_files(c),a,b)
    p.require(seal_matches(c,quality.admission(b)),"profile_runtime_unverified")
    p.checkout(p.LOCAL,rev)
    p.checkout(p.REMOTE,rev)
    p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
    product.import_remote()
    product.asset_access()
    for k in ("local_config","local_manifest","remote_manifest"):
        p.atomic(product.paths(c)[k],b[k])
    p.require(product.read_files(c)==b and product.invariants(c)==inv and fetch.read_receipt(c)==receipt,"installed_state_drift")

def installed(c,rev,values,old_c003,data,receipt,inv,meta,candidate):
    fetch.installed(c,rev,C005_NEW,values,old_c003,data,receipt,inv)
    p.require(workers.read_workers(c)==candidate and workers.fixed(c)==meta["fixed"] and workers.network(c)==meta["network"],"worker_runtime_drift")

def live(c,values,report):
    user="profile_document_"+secrets.token_hex(8)
    for role in ("private","tor"):
        fn=(lambda r:local.client(local.MODEL,"execute",r,user)) if role=="private" else (lambda r:quality.tls_model(values,user,r))
        start=time.monotonic()
        result=fn({"operation":"quick_lookup","profile":role,"query":"FreeBSD","category":"wiki","language":"en","max_results":3,"fetch_top":1})
        evidence=result.get("evidence",[])
        docs=[x for x in evidence if isinstance(x,dict) and x.get("kind")=="document"] if isinstance(evidence,list) else []
        report["probes"][role]={"status":result.get("status"),"profile":result.get("profile"),
            "evidence":len(evidence) if isinstance(evidence,list) else 0,"document_evidence":len(docs),
            "fetched_documents":result.get("fetched_documents"),"fetch_attempted":result.get("fetch_attempted"),
            "error":result.get("error"),"fetch_errors":result.get("fetch_errors",[]),
            "elapsed_ms":round((time.monotonic()-start)*1000)}
        report["checks"][role+"_document_lookup"]=(result.get("status") in ("ok","partial") and result.get("profile")==role
            and result.get("lookup_mode")=="document_enriched" and result.get("fetched_documents")==result.get("fetch_attempted")==1
            and bool(docs) and all(isinstance(x,dict) and x.get("profile")==role and isinstance(x.get("engines"),list) and bool(x["engines"]) for x in evidence)
            and any(isinstance(x.get("excerpt"),str) and "freebsd" in x["excerpt"].casefold() for x in docs))
    product.static_gate(values,report)
    report["checks"]["local_service_isolation"]=local.service_check(local.load_install(report["revision"])[0])
    report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(report["checks"].values()),"profile_document_acceptance")

def restore(c,rev,path,values,old_c003,before,receipt,inv,meta,candidate,report):
    old,new=load(path,rev,before,inv)
    for checkout in (p.LOCAL,p.REMOTE):
        pin=m.git(checkout,"rev-parse","HEAD")
        p.require(pin in (OLD,rev),"unrelated_revision")
        p.clean_repo(checkout,pin)
    validate_known_state(product.read_files(c),old,new)
    product.freeze(c)
    with c.lock():
        switch(c,OLD,new,old,inv,receipt)
    local.load_install(OLD)
    remote.load_install(OLD,old_c003,old["ingress"])
    product.resume(c)
    installed(c,OLD,values,old_c003,old,receipt,inv,meta,candidate)
    report["rollback_checks"]={"exact_gateway_state":True,"worker_runtime_preserved":True,"seal_current":True}

def run(action,rev,report):
    stage="preflight"
    mutated=frozen=False
    c=None
    path=directory(rev)
    try:
        revisions(rev)
        c=batch.trusted_candidate(rev)
        values,old_c003,inv,before,receipt,meta,candidate=accepted(c)
        if action=="rollback":
            stage="rollback"
            restore(c,rev,path,values,old_c003,before,receipt,inv,meta,candidate,report)
            report["status"]="rolled_back"
            return
        after=transition(before,rev)
        if action=="verify":
            load(path,rev,before,inv)
            installed(c,rev,values,old_c003,after,receipt,inv,meta,candidate)
            report["status"]="verified"
            return
        installed(c,OLD,values,old_c003,before,receipt,inv,meta,candidate)
        report["checks"]["accepted_baseline"]=True
        if action=="inspect":
            report["status"]="inspection_ready"
            return
        stage="transfer"
        for checkout in (p.LOCAL,p.REMOTE):
            m.command("git","-C",str(checkout),"fetch","--no-tags",str(ROOT),rev,timeout=60)
            m.command("git","-C",str(checkout),"cat-file","-e",rev+"^{commit}")
        stage="backup"
        save(path,rev,before,after,inv)
        stage="freeze"
        frozen=True
        product.freeze(c)
        stage="switch"
        with c.lock():
            p.require(product.read_files(c)==before and seal_matches(c,quality.admission(before)),"profile_runtime_unverified")
            mutated=True
            switch(c,rev,before,after,inv,receipt)
        stage="operator_gate"
        local.load_install(rev)
        remote.load_install(rev,old_c003,after["ingress"])
        m.operator_gate(report)
        product.resume(c)
        frozen=False
        stage="acceptance"
        live(c,values,report)
        stage="postflight"
        installed(c,rev,values,old_c003,after,receipt,inv,meta,candidate)
        report["checks"]["seal_current"]=True
        report["status"]="profile_document_lookup_ready_native_update_pending"
        p.atomic(path/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status="migration_failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        if mutated:
            try:
                restore(c,rev,path,values,old_c003,before,receipt,inv,meta,candidate,report)
                report["rollback"]="restored"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
        elif frozen and c is not None and not os.path.lexists(p.FAULT):
            try:
                product.resume(c)
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("inspect","apply","verify","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C007ProfileDocument","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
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
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("inspection_ready","verified","rolled_back","profile_document_lookup_ready_native_update_pending") else 1

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Guarded AI rate-quota removal on the accepted C006 runtime."""
import argparse
import fcntl
import json
import os
import re
import secrets
import signal
import stat
import sys
import c006_profile_visual_migrate as visual
import c006_profile_visual_followup as followup
import c004_profile_quality_migrate as quality
import c006_c007_product_migrate as product
from c006_c007_product_migrate import p,m,batch,local,remote
from tethys_quality.ai_rate_migration import OLD,transition
from tethys_quality.product_migration import FILES,validate_known_state
from tethys_quality.profile_fetch_migration import C005_NEW
from tethys_quality.profile_search import seal_matches

ROOT=batch.ROOT
BASE="316475656f9fc811203da83c875466e620136b1e"
RUNTIME={"src/tethys_evidence/gateway_dispatch.py","src/tethys_evidence/gateway_local.py",
    "src/tethys_remote/ingress.py","src/tethys_quality/ai_rate_migration.py",
    "scripts/c008_ai_rate_migrate.py","scripts/build_owui_simple_tool.py","deploy/open-webui/simple_adapter.py"}

def context(rev):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.clean_repo(ROOT,rev)
    p.source_access(ROOT)
    p.require(not m.git(ROOT,"diff","--name-only",C005_NEW,rev,"--",*m.PARITY),"c005_source_parity")
    changes=set(m.git(ROOT,"diff","--name-only",BASE,rev).splitlines())
    p.require("scripts/c008_ai_rate_migrate.py" in changes and all(x in RUNTIME or x=="CHECKPOINT.md"
        or x.startswith(("docs/","tests/",".github/workflows/")) for x in changes),"ai_rate_scope")
    c=batch.trusted_candidate(rev)
    values,old_c003,inv,older,receipt,meta,candidate=visual.accepted(c)
    path=visual.directory(OLD)
    _,before=visual.load(path,OLD,older,inv)
    r=json.loads(remote.inspect.read(path/"result.json",65536))
    checks=r.get("checks",{})
    p.require(r.get("revision")==OLD and r.get("status") in
        ("profile_visual_ready_provider_review","profile_visual_ready_native_update_pending")
        and set(checks)==followup.EXPECTED and all(v is True for v in checks.values()),"accepted_visual_receipt")
    after=transition(before,rev)
    return c,values,old_c003,inv,before,after,receipt,meta,candidate

def directory(rev):
    p.require(re.fullmatch(r"[a-f0-9]{40}",rev) is not None,"invalid_revision")
    return product.STATE/("C008AIRate-"+rev[:12]+"-state")

def metadata(rev,before,after,inv):
    return {"old":OLD,"new":rev,"invariants":inv,"before":{k:p.sha(v) for k,v in before.items()},
        "after":{k:p.sha(v) for k,v in after.items()}}

def save(path,rev,before,after,inv):
    p.require(not os.path.lexists(path),"migration_state_exists")
    batch.operator.trusted(product.STATE,True)
    path.mkdir(mode=0o700)
    for k in FILES:
        for label,data in (("before",before),("after",after)):
            p.atomic(path/(k+"."+label),data[k],mode=0o600,uid=0,gid=0)
    p.atomic(path/"metadata.json",p.canonical(metadata(rev,before,after,inv)),mode=0o600,uid=0,gid=0)

def verify_backup(path,rev,before,after,inv):
    batch.operator.trusted(path,True)
    p.require(stat.S_IMODE(path.stat().st_mode)==0o700,"backup_mode")
    p.require(json.loads(remote.inspect.read(path/"metadata.json",65536))==metadata(rev,before,after,inv),"backup_metadata")
    for k in FILES:
        for label,data in (("before",before),("after",after)):
            p.require(remote.inspect.read(path/(k+"."+label),65536)==data[k],"backup_bytes")

def expected(inv,data):
    return inv|{"ingress":p.sha(data["ingress"])}

def switch(c,rev,a,b,inv,receipt):
    product.quiescent(c)
    current=product.read_files(c)
    validate_known_state(current,a,b)
    p.require(product.invariants(c)==expected(inv,current) and visual.fetch.read_receipt(c)==receipt,"unrelated_runtime_changed")
    p.require(seal_matches(c,quality.admission(b)),"profile_runtime_unverified")
    p.checkout(p.LOCAL,rev)
    p.checkout(p.REMOTE,rev)
    p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
    product.import_remote()
    product.asset_access()
    for k in ("local_config","local_manifest","ingress","remote_manifest"):
        p.atomic(product.paths(c)[k],b[k])
    remote.reload_nginx()
    p.require(product.read_files(c)==b and product.invariants(c)==expected(inv,b)
        and visual.fetch.read_receipt(c)==receipt,"installed_state_drift")

def ingress_probe(values):
    # Invalid authenticated requests exercise both actual TLS paths without
    # consuming provider quota, uploading a file, or launching a backend job.
    user="ai_rate_"+secrets.token_hex(8)
    for _ in range(16):
        model=quality.tls_model(values,user,{"operation":"search","profile":"standard","query":""})
        consent=visual.tls_consent(values,user,"attachment_remove",{"profile":"standard"})
        p.require(model.get("status")==consent.get("status")=="invalid_request","ai_ingress_contract")
    return True

def run(action,rev,report):
    c,values,old_c003,inv,before,after,receipt,meta,candidate=context(rev)
    path=directory(rev)
    def installed(pin,data):
        visual.installed(c,pin,values,old_c003,data,receipt,expected(inv,data),meta,candidate)
    def restore():
        verify_backup(path,rev,before,after,inv)
        for checkout in (p.LOCAL,p.REMOTE):
            pin=m.git(checkout,"rev-parse","HEAD")
            p.require(pin in (OLD,rev),"unrelated_revision")
            p.clean_repo(checkout,pin)
        product.freeze(c)
        with c.lock():
            switch(c,OLD,after,before,inv,receipt)
        local.load_install(OLD)
        remote.load_install(OLD,old_c003,before["ingress"])
        product.resume(c)
        installed(OLD,before)
    if action=="rollback":
        restore()
        report["status"]="rolled_back"
        return
    if action=="verify":
        verify_backup(path,rev,before,after,inv)
        installed(rev,after)
        report["checks"]["ai_tls_no_time_quota"]=ingress_probe(values)
        report["status"]="verified"
        return
    installed(OLD,before)
    report["checks"]["accepted_baseline"]=True
    if action=="inspect":
        report["status"]="inspection_ready"
        return
    for checkout in (p.LOCAL,p.REMOTE):
        m.command("git","-C",str(checkout),"fetch","--no-tags",str(ROOT),rev,timeout=60)
        m.command("git","-C",str(checkout),"cat-file","-e",rev+"^{commit}")
    save(path,rev,before,after,inv)
    frozen=mutated=False
    try:
        frozen=True
        product.freeze(c)
        with c.lock():
            p.require(product.read_files(c)==before,"baseline_drift")
            mutated=True
            switch(c,rev,before,after,inv,receipt)
        local.load_install(rev)
        remote.load_install(rev,old_c003,after["ingress"])
        product.resume(c)
        frozen=False
        report["checks"]["ai_tls_no_time_quota"]=ingress_probe(values)
        product.static_gate(values,report)
        installed(rev,after)
        report["checks"]["runtime_invariants_preserved"]=True
        report["status"]="ai_rate_quotas_removed"
        p.atomic(path/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt):
        if mutated:
            try:
                restore()
                report["rollback"]="restored"
            except Exception:
                report["rollback"]="review_required"
        elif frozen and not os.path.lexists(p.FAULT):
            try:
                product.resume(c)
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"
        raise

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("inspect","apply","verify","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008AIRate","revision":args.revision,"status":"migration_failed","checks":{}}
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
    return 0 if report["status"] in ("inspection_ready","ai_rate_quotas_removed","verified","rolled_back") else 1

if __name__=="__main__":
    sys.exit(main())

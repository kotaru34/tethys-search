#!/usr/bin/env python3
"""C005 operator-only pin + authenticated profile fetch transition."""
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
import c004_profile_quality_migrate as quality
import c004_profile_migrate as prior
import c006_c007_product_migrate as product
from c006_c007_product_migrate import p,m,batch,local,remote
from tethys_quality.profile_fetch_migration import OLD,C005_OLD,C005_NEW,transition
from tethys_quality.profile_search import seal_matches
from tethys_quality.product_migration import FILES,validate_known_state
from tethys_search.fetch_policy import target
from tethys_quality.profile_fetch_acceptance import observe,TOR_HOME,DEBIAN_ABOUT

ROOT=batch.ROOT
BASE=m.C005
RFC="https://www.rfc-editor.org/rfc/rfc2606.html"
ONION=TOR_HOME
REQUIRED={"accepted_baseline","family_anonymous_denied","family_cross_origin_denied",
          "local_service_isolation","native_proxy_paths_denied","no_guard_fault","private_fetch_denied",
          "private_lookup","private_quick_lookup_denied","seal_current","standard_lookup",
          "tor_fetch_denied","tor_lookup","tor_quick_lookup_denied"}
# Earlier receipt contains 14 named checks (operator receipt is authoritative).
RUNTIME={"scripts/c005.py","scripts/c006_c007.py","scripts/c005_profile_fetch_migrate.py",
    "scripts/c006_c007_q_boot_fixture.py","scripts/c006_c007_q_settings_check.py",
    "scripts/c006_c007_yuki_setup.py","scripts/c006_c007_yuki_install.py",
    "src/tethys_quality/profile_search.py","src/tethys_quality/profile_fetch.py","src/tethys_quality/profile_fetch_acceptance.py",
    "src/tethys_quality/profile_engines.py","src/tethys_quality/profile_fetch_migration.py",
    "src/tethys_quality/measure.py","src/tethys_evidence/gateway_contract.py",
    "src/tethys_evidence/gateway_dispatch.py","src/tethys_evidence/gateway_backend.py",
    "src/tethys_evidence/gateway_service.py","src/tethys_evidence/gateway_local.py",
    "src/tethys_evidence/gateway_cache.py","src/tethys_remote/profile_catalog.py",
    "src/tethys_remote/search_web.py","src/tethys_remote/harness.py",
    "scripts/build_owui_tool.py","deploy/open-webui/native_adapter.py",
    "deploy/open-webui/registry_check.py","deploy/open-webui/profile_smoke.py",
    "deploy/open-webui/product_check.py"}

def directory(rev):
    p.require(re.fullmatch(r"[a-f0-9]{40}",rev) is not None,"invalid_revision")
    return product.STATE/("C005ProfileFetch-"+rev[:12]+"-state")

def revisions(rev):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.clean_repo(ROOT,rev)
    p.source_access(ROOT)
    p.require(m.git(ROOT,"diff","--name-only",C005_OLD,C005_NEW)=="scripts/c005.py","c005_change_scope")
    p.require(not m.git(ROOT,"diff","--name-only",C005_NEW,rev,"--",*m.PARITY),"c005_source_parity")
    changes=set(m.git(ROOT,"diff","--name-only",OLD,rev).splitlines())
    p.require("scripts/c005_profile_fetch_migrate.py" in changes and all(x in RUNTIME or x in ("README.md","CHECKPOINT.md") or x.startswith(("docs/","tests/",".github/workflows/")) for x in changes),"profile_fetch_scope")

def accepted(c):
    values,old_c003,inv,older=quality.accepted(c)
    path=quality.directory(OLD)
    _,before=quality.load(path,OLD,older,inv)
    receipt=json.loads(remote.inspect.read(path/"result.json",65536))
    checks=receipt.get("checks",{})
    p.require(receipt.get("revision")==OLD and receipt.get("status")=="profile_lookup_ready_native_update_pending"
        and set(checks)==REQUIRED and all(v is True for v in checks.values()),"accepted_lookup_receipt")
    return values,old_c003,inv,before

def read_receipt(c):
    return remote.inspect.read(c.RECEIPT,65536)

def save(path,rev,before,after,inv,receipt_old,receipt_new):
    p.require(not os.path.lexists(path),"migration_state_exists")
    batch.operator.trusted(product.STATE,True)
    path.mkdir(mode=0o700)
    for k in (*FILES,"c005_receipt"):
        for label,data,receipt in (("before",before,receipt_old),("after",after,receipt_new)):
            p.atomic(path/(k+"."+label),receipt if k=="c005_receipt" else data[k],mode=0o600,uid=0,gid=0)
    meta={"old":OLD,"new":rev,"c005_old":C005_OLD,"c005_new":C005_NEW,"invariants":inv,
          "before":{k:p.sha(v) for k,v in (before|{"c005_receipt":receipt_old}).items()},
          "after":{k:p.sha(v) for k,v in (after|{"c005_receipt":receipt_new}).items()}}
    p.atomic(path/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)

def load(path,rev,baseline,inv):
    batch.operator.trusted(path,True)
    p.require(stat.S_IMODE(path.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(remote.inspect.read(path/"metadata.json",65536))
    p.require(meta["old"]==OLD and meta["new"]==rev and meta["c005_old"]==C005_OLD and meta["c005_new"]==C005_NEW and meta["invariants"]==inv,"backup_revision")
    sets=[]
    for label in ("before","after"):
        data={k:remote.inspect.read(path/(k+"."+label),65536) for k in (*FILES,"c005_receipt")}
        p.require({k:p.sha(v) for k,v in data.items()}==meta[label],"backup_file_hashes")
        receipt=data.pop("c005_receipt")
        sets.append((data,receipt))
    (before,old),(after,new)=sets
    p.require(before==baseline and (after,new)==transition(before,old,rev),"backup_transition")
    return before,after,old,new

def transfer(rev):
    for path in (BASE,p.LOCAL,p.REMOTE):
        for pin in ((C005_NEW,) if path==BASE else (C005_NEW,rev)):
            m.command("git","-C",str(path),"fetch","--no-tags",str(ROOT),pin,timeout=60)
            m.command("git","-C",str(path),"cat-file","-e",pin+"^{commit}")
    for path in (p.LOCAL,p.REMOTE):
        p.require(not m.git(path,"diff","--name-only",OLD,rev,"--","deploy/c008","deploy/c008-remote","deploy/fetch","deploy/searxng"),"unit_or_base_change")

def switch(c,rev,c005_pin,known_a,known_b,receipt_a,receipt_b,inv):
    product.quiescent(c)
    p.require(product.invariants(c)==inv,"unrelated_runtime_changed")
    validate_known_state(product.read_files(c),known_a,known_b)
    p.require(read_receipt(c) in (receipt_a,receipt_b),"c005_receipt_drift")
    p.checkout(BASE,c005_pin)
    p.atomic(c.RECEIPT,receipt_b)
    p.checkout(p.LOCAL,rev)
    p.checkout(p.REMOTE,rev)
    p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
    product.import_remote()
    product.asset_access()
    for k in ("local_config","local_manifest","remote_manifest"):
        p.atomic(product.paths(c)[k],known_b[k])
    p.require(product.read_files(c)==known_b and read_receipt(c)==receipt_b and product.invariants(c)==inv,"installed_state_drift")

def installed(c,rev,c005_pin,values,old_c003,data,receipt,inv):
    for path,pin in ((BASE,c005_pin),(p.LOCAL,rev),(p.REMOTE,rev)):
        p.clean_repo(path,pin)
    p.require(product.read_files(c)==data and read_receipt(c)==receipt,"installed_bytes_drift")
    p.require(product.invariants(c)==inv,"unrelated_runtime_changed")
    local.load_install(rev)
    remote.load_install(rev,old_c003,data["ingress"])
    product.asset_access()
    product.sockets_gate()
    product.core_settings_gate(data)
    m.verified_c005(c005_pin)
    product.quiescent(c)
    with c.lock():
        p.require(seal_matches(c,quality.admission(data)),"profile_runtime_unverified")

def live_gate(c,values,report):
    checks=report["checks"]
    def fetch(label,role,url,fn,*,mode="documentation",markers=()):
        start=time.monotonic()
        result=fn({"operation":"fetch","profile":role,"url":url,"mode":mode,"max_chars":3000})
        observation=observe(result,role,url,markers)
        observation.update(elapsed_ms=round((time.monotonic()-start)*1000),mode=mode)
        report["probes"][label]=observation
        return observation
    user="profile_fetch_"+secrets.token_hex(8)
    for role,fn in (("private",lambda r:local.client(local.MODEL,"execute",r,user)),
                    ("tor",lambda r:quality.tls_model(values,user,r))):
        label=role+"_rfc"
        checks[label]=fetch(label,role,RFC,fn)["content_observed"]
        p.require(checks[label],"profile_fetch_incomplete")
    # Changed extraction mode is a new hypothesis for the previously
    # empty home page. A distinct documented static onion page is a
    # second independent content fixture, not a retry of the provider.
    home=fetch("tor_onion_home_auto","tor",ONION,lambda r:quality.tls_model(values,user,r),
               mode="auto",markers=("tor",))
    debian=fetch("tor_onion_debian","tor",DEBIAN_ABOUT,lambda r:quality.tls_model(values,user,r),
                 markers=("debian","operating system"))
    checks["tor_onion"]=home["content_observed"] or debian["content_observed"]
    p.require(checks["tor_onion"],"profile_onion_content_unobserved")
    for label,row in (("private_onion_denied",{"operation":"fetch","profile":"private","url":ONION}),
        ("tor_local_denied",{"operation":"fetch","profile":"tor","url":"http://127.0.0.1/"})):
        result=local.client(local.MODEL,"execute",row,user)
        checks[label]=result.get("status")=="invalid_request" and result.get("profile")==row["profile"]
    # One benign Ahmia request. Provider failures are reported independently
    # of whether the C005 fetch path is correct.
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"tor","category":"onion","query":"Tor Project","max_results":3},user)
    hits=r.get("results",[])
    report["probes"]["ahmia"]={"status":r.get("status"),"profile":r.get("profile"),"results":len(hits) if isinstance(hits,list) else 0,
        "engine_failures":r.get("engine_failures",[]),"engines_returned":r.get("engines_returned",[]),"error":r.get("error")}
    checks["ahmia_scope"]=r.get("profile")=="tor" and isinstance(hits,list) and (r.get("category")=="onion" or (not hits and r.get("status") in ("unavailable","blocked","rate_limited","insufficient","no_results"))) and all(
        isinstance(x,dict) and x.get("profile")=="tor" and x.get("engines")==["ahmia"] and target(x.get("url"),"tor").onion for x in hits)
    report["probes"]["ahmia"]["content_observed"]=bool(hits) and checks["ahmia_scope"]
    product.static_gate(values,report)
    checks["local_service_isolation"]=local.service_check(local.load_install(report["revision"])[0])
    checks["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(checks.values()),"profile_fetch_acceptance_failed")

def restore(c,rev,path,values,old_c003,baseline,inv,report):
    old,new,receipt_old,receipt_new=load(path,rev,baseline,inv)
    for checkout,pins in ((BASE,(C005_OLD,C005_NEW)),(p.LOCAL,(OLD,rev)),(p.REMOTE,(OLD,rev))):
        head=m.git(checkout,"rev-parse","HEAD")
        p.require(head in pins,"unrelated_revision")
        p.clean_repo(checkout,head)
    validate_known_state(product.read_files(c),old,new)
    p.require(product.invariants(c)==inv and read_receipt(c) in (receipt_old,receipt_new),"unrelated_runtime_changed")
    product.freeze(c)
    with c.lock():
        switch(c,OLD,C005_OLD,new,old,receipt_new,receipt_old,inv)
    local.load_install(OLD)
    remote.load_install(OLD,old_c003,old["ingress"])
    m.operator_gate({})
    product.resume(c)
    installed(c,OLD,C005_OLD,values,old_c003,old,receipt_old,inv)
    report["rollback_checks"]={"exact_c005_pin_and_receipt":True,"exact_gateway_state":True,"seal_current":True}

def run(action,rev,report):
    stage="preflight"
    mutated=frozen=False
    c=None
    path=directory(rev)
    try:
        revisions(rev)
        c=batch.trusted_candidate(rev)
        values,old_c003,inv,before=accepted(c)
        if action=="rollback":
            stage="rollback"
            restore(c,rev,path,values,old_c003,before,inv,report)
            report["status"]="rolled_back"
            return
        if action=="verify":
            _,after,_,receipt_new=load(path,rev,before,inv)
            installed(c,rev,C005_NEW,values,old_c003,after,receipt_new,inv)
            report["status"]="verified"
            return
        receipt_old=read_receipt(c)
        after,receipt_new=transition(before,receipt_old,rev)
        installed(c,OLD,C005_OLD,values,old_c003,before,receipt_old,inv)
        report["checks"]["accepted_baseline"]=True
        if action=="inspect":
            report["status"]="inspection_ready"
            return
        stage="transfer"
        transfer(rev)
        stage="backup"
        save(path,rev,before,after,inv,receipt_old,receipt_new)
        stage="freeze"
        frozen=True
        product.freeze(c)
        stage="switch"
        with c.lock():
            p.require(product.read_files(c)==before and read_receipt(c)==receipt_old and seal_matches(c,quality.admission(before)),"profile_runtime_unverified")
            mutated=True
            switch(c,rev,C005_NEW,before,after,receipt_old,receipt_new,inv)
        stage="operator_gate"
        local.load_install(rev)
        remote.load_install(rev,old_c003,after["ingress"])
        m.verified_c005(C005_NEW)
        m.operator_gate(report)
        product.resume(c)
        frozen=False
        stage="acceptance"
        live_gate(c,values,report)
        stage="postflight"
        installed(c,rev,C005_NEW,values,old_c003,after,receipt_new,inv)
        report["checks"]["seal_current"]=True
        report["status"]="profile_fetch_ready_native_update_pending"
        p.atomic(path/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status="migration_failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        if mutated:
            try:
                restore(c,rev,path,values,old_c003,before,inv,report)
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
    report={"checkpoint":"C005ProfileFetch","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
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
    return 0 if report["status"] in ("inspection_ready","verified","rolled_back","profile_fetch_ready_native_update_pending") else 1
if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Profile gateway migration from exact accepted Search quality revision."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import time
import sys
import c006_c007_q_quality_migrate as q
import c006_c007_product_migrate as product
from c006_c007_product_migrate import p,m,batch,local,remote
import c004_external_observe as ext
from tethys_quality.profile_migration import OLD,MUTABLE,transition
from tethys_quality.product_migration import FILES,validate_known_state
from tethys_quality.profile_search import runtime_seal,seal_matches
from tethys_quality.final_acceptance import receipt_checks

ROOT=batch.ROOT
# Scope is explicit for deployed code. Acceptance scripts/docs/tests are inert.
RUNTIME={"src/tethys_evidence/gateway_backend.py","src/tethys_evidence/gateway_dispatch.py",
         "src/tethys_evidence/gateway_local.py","src/tethys_evidence/gateway_service.py",
         "src/tethys_quality/profile_search.py","src/tethys_quality/profile_review.py",
         "src/tethys_quality/profile_migration.py","src/tethys_quality/acceptance_workload.py",
         "src/tethys_quality/final_acceptance.py","src/tethys_remote/harness.py",
         "src/tethys_remote/search_web.py","src/tethys_remote/toolkit.py",
         "scripts/c006_c007.py","scripts/c006_c007_gateway_install.py",
         "scripts/c004_profile_migrate.py","scripts/c004_profile_review.py",
         "scripts/c004_external_observe.py","scripts/c004_router_xfrm_fixture.py",
         "scripts/c009_acceptance.py","scripts/c009_workload.py","scripts/c009_core_registry.py",
         "scripts/build_owui_tool.py","scripts/c006_c007_owui_product_check.py",
         "deploy/open-webui/native_adapter.py","deploy/open-webui/native_smoke.py",
         "deploy/open-webui/registry_check.py","deploy/open-webui/profile_smoke.py","deploy/open-webui/product_check.py"}

def directory(rev):
    return product.STATE/("C004ProfileGateway-"+rev[:12]+"-state")

def scope(rev):
    changes=set(m.git(ROOT,"diff","--name-only",OLD,rev).splitlines())
    p.require("scripts/c004_profile_migrate.py" in changes and all(x in RUNTIME or x in ("README.md","CHECKPOINT.md") or x.startswith(("docs/","tests/",".github/workflows/")) for x in changes),"profile_migration_scope")

def accepted(c):
    values,old_c003,original=q.accepted()
    oldpath=q.directory(OLD)
    inv,_,before=q.load(oldpath,OLD,original)
    receipt=json.loads(remote.inspect.read(oldpath/"result.json",65536))
    p.require(all(receipt_checks(receipt,OLD).values()),"accepted_receipt_incomplete")
    return values,old_c003,inv,before

def baseline(c,report):
    with c.lock():
        p.idle(c)
        v,cid,fp=c.c004_state()
        # The installed C004 settings originated from the accepted C003
        # baseline, not the later Standard Q10/Q20 family settings.
        import c003_config
        settings=c003_config.settings_candidate((c.base.DEPLOY/"settings.wikidata.yml.example").read_text())
        for role in ("private","tor"):
            path=c.c4rt.STATE/role/"settings/settings.yml"
            p.require(p.read_regular(path,65536)==c.c4cfg.settings(settings,role).encode(),"worker_settings_drift")
        seal=runtime_seal(c)
        states={"standard":ext.container_diagnostic(c,cid,v["expected_exit"],"standard")["state"],
                "private":ext.container_diagnostic(c,c.c4rt.NAMES["private"],v["expected_exit"],"private")["state"],
                "tor":ext.tor_diagnostic(c)["state"]}
        report["baseline"]=states
        p.require(states=={"standard":"distinct_standard","private":"expected_exit","tor":"tor_verified"},"profile_exit_unverified")
        p.require(runtime_seal(c)==seal,"profile_runtime_changed")
        return {"profiles":["private","tor"],"runtime_sha256":seal}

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

def load(path,rev,baseline_bytes):
    batch.operator.trusted(path,True)
    p.require(stat.S_IMODE(path.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(remote.inspect.read(path/"metadata.json",65536))
    p.require(meta["old"]==OLD and meta["new"]==rev,"backup_revision")
    sets=[]
    for label in ("before","after"):
        data={k:remote.inspect.read(path/(k+"."+label),65536) for k in FILES}
        p.require({k:p.sha(v) for k,v in data.items()}==meta[label],"backup_file_hashes")
        sets.append(data)
    before,after=sets
    admission=json.loads(after["local_config"])["profile_search"]
    p.require(before==baseline_bytes and after==transition(before,rev,admission),"backup_transition")
    return meta["invariants"],before,after

def switch(c,rev,before,after,inv):
    product.quiescent(c)
    product.verify_fixed(c,inv)
    validate_known_state(product.read_files(c),before,after)
    p.checkout(p.LOCAL,rev)
    p.checkout(p.REMOTE,rev)
    p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
    product.import_remote()
    product.asset_access()
    for k in MUTABLE:
        p.atomic(product.paths(c)[k],after[k])
    p.require(product.read_files(c)==after and product.invariants(c)==inv,"installed_state_drift")

def live_gate(c,values,report):
    # One fixed public query per profile; no retries. Real Unix gateway
    # and authenticated HTTPS bridge are distinct observations.
    user="profile_"+secrets.token_hex(8)
    checks=report["checks"]
    def query(role):
        return {"operation":"search","profile":role,"category":"wiki","query":"FreeBSD","language":"en","max_results":3}
    def observed(r,role):
        hits=r.get("results",[])
        return (r.get("status") in ("ok","partial") and r.get("profile")==role and
                isinstance(hits,list) and 1<=len(hits)<=3 and
                all(isinstance(x,dict) and x.get("profile")==role for x in hits) and
                any("wikipedia" in x.get("engines",[]) for x in hits))
    def probe(label,role,fn):
        start=time.monotonic()
        r=fn(query(role))
        report["probes"][label]={"status":r.get("status"),"profile":r.get("profile"),
            "results":len(r.get("results",[])),"elapsed_ms":round((time.monotonic()-start)*1000),
            "error":r.get("error")}
        checks[label]=observed(r,role)
        p.require(checks[label],"profile_search_incomplete")
    # Local private and remote Tor are enough to cover the two selected
    # workers and the real remote TLS bridge without redundant queries.
    probe("private_local","private",lambda r:local.client(local.MODEL,"execute",r,user))
    # RemoteClient normally binds no local source; loopback operator probe
    # uses the accepted remote TLS probe's loopback source explicitly.
    import base64,http.client,ssl
    host=values[0]
    ctx=ssl.create_default_context(cafile=str(remote.STATE/"ca.pem"))
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    passwords=remote.credentials()
    def tls(req,role="model",action="execute"):
        conn=http.client.HTTPSConnection(host,18444,timeout=385,context=ctx,source_address=("127.0.0.1",0))
        try:
            headers={"Host":host,"Content-Type":"application/json","Connection":"close",
                     "Authorization":"Basic "+base64.b64encode(("c008-"+role+":"+passwords[role]).encode()).decode()}
            conn.request("POST","/v1/tool" if role=="model" else "/v1/consent",body=p.canonical({"action":action,"user":user,"chat":"fixture","request":req}),headers=headers)
            res=conn.getresponse()
            raw=res.read(256*1024+1)
            p.require(res.status==200 and len(raw)<=256*1024,"profile_tls_response")
            return json.loads(raw)
        finally:
            conn.close()
    probe("tor_tls","tor",tls)
    time.sleep(5.1)
    denied=tls({"profile":"private"},"consent","attachment_add")
    checks["tls_consent_profile_denied"]=denied.get("status")=="blocked"
    for role in ("private","tor"):
        denied=local.client(local.MODEL,"execute",{"operation":"pdf","profile":role},user)
        checks[role+"_pdf_denied"]=denied.get("status") in ("blocked","unsupported") and denied.get("profile")==role
        denied=local.client(local.CONSENT,"attachment_add",{"profile":role},user)
        checks[role+"_consent_denied"]=denied.get("status")=="blocked"
    # Existing Standard query is a separate synthetic user and operation.
    r=local.client(local.MODEL,"execute",query("standard"),user+"_standard")
    checks["standard_search"]=r.get("status") in ("ok","partial") and r.get("profile")=="standard" and bool(r.get("results"))
    product.static_gate(values,report)
    checks["local_service_isolation"]=local.service_check(local.load_install(report["revision"])[0])
    checks["remote_service_isolation"]=remote.services_ok()
    checks["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(checks.values()),"profile_acceptance_failed")

def restore(c,rev,path,values,old_c003,before,report):
    inv,old,new=load(path,rev,before)
    for checkout in (p.LOCAL,p.REMOTE):
        head=m.git(checkout,"rev-parse","HEAD")
        p.require(head in (OLD,rev),"unrelated_revision")
        p.clean_repo(checkout,head)
    validate_known_state(product.read_files(c),old,new)
    p.require(product.invariants(c)==inv,"unrelated_runtime_changed")
    product.freeze(c)
    with c.lock():
        switch(c,OLD,new,old,inv)
    local.load_install(OLD)
    remote.load_install(OLD,old_c003,old["ingress"])
    m.operator_gate({})
    product.resume(c)
    q.check_install(c,OLD,values,old_c003,old,inv)
    rb={}
    for role in ("private","tor"):
        r=local.client(local.MODEL,"execute",{"operation":"search","profile":role,"query":"fixture"},"rollback_"+secrets.token_hex(8))
        rb[role+"_denied"]=r.get("status")=="blocked"
    p.require(all(rb.values()),"rollback_profile_denial")
    report["rollback_checks"]=rb

def run(action,rev,report):
    stage="preflight"
    mutated=frozen=False
    c=None
    path=directory(rev)
    try:
        m.revisions(rev)
        scope(rev)
        c=batch.trusted_candidate(rev)
        values,old_c003,inv,before=accepted(c)
        if action=="rollback":
            stage="rollback"
            restore(c,rev,path,values,old_c003,before,report)
            report["status"]="rolled_back"
            return
        if action=="verify":
            _,_,after=load(path,rev,before)
            q.check_install(c,rev,values,old_c003,after,inv)
            with c.lock():
                p.require(seal_matches(c,json.loads(after["local_config"])["profile_search"]),"profile_runtime_unverified")
            report["status"]="verified"
            return
        q.check_install(c,OLD,values,old_c003,before,inv)
        report["checks"]["accepted_baseline"]=True
        stage="profile_baseline"
        admission=baseline(c,report)
        report["checks"]["profile_baseline"]=True
        after=transition(before,rev,admission)
        if action=="inspect":
            report["status"]="inspection_ready"
            return
        stage="transfer"
        product.transfer(rev)
        stage="backup"
        save(path,rev,before,after,inv)
        stage="freeze"
        frozen=True
        product.freeze(c)
        stage="switch"
        with c.lock():
            p.require(product.read_files(c)==before and seal_matches(c,admission),"profile_runtime_unverified")
            mutated=True
            switch(c,rev,before,after,inv)
        stage="operator_gate"
        local.load_install(rev)
        remote.load_install(rev,old_c003,after["ingress"])
        m.operator_gate(report)
        product.resume(c)
        frozen=False
        stage="acceptance"
        live_gate(c,values,report)
        stage="postflight"
        q.check_install(c,rev,values,old_c003,after,inv)
        with c.lock():
            p.require(seal_matches(c,admission),"profile_runtime_unverified")
        report["checks"]["seal_current"]=True
        report["status"]="profile_gateway_ready_native_update_pending"
        p.atomic(path/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status="migration_failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        if mutated:
            try:
                restore(c,rev,path,values,old_c003,before,report)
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
    report={"checkpoint":"C004ProfileGateway","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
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
    return 0 if report["status"] in ("inspection_ready","verified","rolled_back","profile_gateway_ready_native_update_pending") else 1

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Revision-only migration of profile search/lookup from live accepted 1239113d."""
import argparse
import base64
import fcntl
import http.client
import json
import os
import re
import secrets
import signal
import ssl
import stat
import sys
import time
import c004_profile_migrate as prior
import c004_profile_quality_probe as quality
from c006_c007_product_migrate import p,m,batch,local,remote
import c006_c007_product_migrate as product
from tethys_quality.profile_refresh import OLD,transition
from tethys_quality.profile_search import seal_matches
from tethys_quality.product_migration import FILES,validate_known_state

ROOT=batch.ROOT
RUNTIME={"src/tethys_quality/profile_relevance.py","src/tethys_quality/profile_search.py",
         "src/tethys_quality/profile_refresh.py","src/tethys_evidence/gateway_backend.py",
         "src/tethys_evidence/gateway_dispatch.py","src/tethys_remote/search_web.py",
         "src/tethys_remote/harness.py","deploy/open-webui/native_adapter.py",
         "deploy/open-webui/registry_check.py","deploy/open-webui/profile_smoke.py",
         "deploy/open-webui/product_check.py","scripts/build_owui_tool.py",
         "scripts/c006_c007.py","scripts/c004_profile_quality_probe.py",
         "scripts/c004_profile_quality_migrate.py"}
REQUIRED={"accepted_baseline","family_anonymous_denied","family_cross_origin_denied",
          "local_service_isolation","native_proxy_paths_denied","no_guard_fault","private_consent_denied",
          "private_local","private_pdf_denied","profile_baseline","remote_service_isolation",
          "seal_current","standard_search","tls_consent_profile_denied","tor_consent_denied",
          "tor_pdf_denied","tor_tls"}

def directory(rev):
    p.require(re.fullmatch(r"[a-f0-9]{40}",rev) is not None,"invalid_revision")
    return product.STATE/("C004ProfileQuality-"+rev[:12]+"-state")

def scope(rev):
    changes=set(m.git(ROOT,"diff","--name-only",OLD,rev).splitlines())
    p.require("scripts/c004_profile_quality_migrate.py" in changes and all(x in RUNTIME or x in ("README.md","CHECKPOINT.md") or x.startswith(("docs/","tests/",".github/workflows/")) for x in changes),"profile_quality_scope")

def accepted(c):
    values,old_c003,expected,original=prior.accepted(c)
    path=prior.directory(OLD)
    inv,_,before=prior.load(path,OLD,original)
    receipt=json.loads(remote.inspect.read(path/"result.json",65536))
    checks=receipt.get("checks",{})
    p.require(receipt.get("revision")==OLD and receipt.get("status")=="profile_gateway_ready_native_update_pending" and set(checks)==REQUIRED and all(v is True for v in checks.values()),"accepted_profile_receipt")
    p.require(inv==expected,"accepted_profile_invariants")
    return values,old_c003,inv,before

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

def admission(data):
    return json.loads(data["local_config"])["profile_search"]

def tls_model(values,user,row):
    host=values[0]
    ctx=ssl.create_default_context(cafile=str(remote.STATE/"ca.pem"))
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    password=remote.credentials()["model"]
    conn=http.client.HTTPSConnection(host,18444,timeout=385,context=ctx,source_address=("127.0.0.1",0))
    try:
        headers={"Host":host,"Content-Type":"application/json","Connection":"close",
                 "Authorization":"Basic "+base64.b64encode(("c008-model:"+password).encode()).decode()}
        conn.request("POST","/v1/tool",body=p.canonical({"action":"execute","user":user,"chat":"fixture","request":row}),headers=headers)
        res=conn.getresponse()
        raw=res.read(256*1024+1)
        p.require(res.status==200 and len(raw)<=256*1024,"profile_tls_response")
        return json.loads(raw)
    finally:
        conn.close()

def lookup_ok(result,role,engine):
    rows=result.get("evidence",[])
    return (result.get("status") in ("ok","partial","ambiguous") and result.get("profile")==role
        and result.get("lookup_mode")=="fast_preview" and result.get("fetched_documents")==0
        and isinstance(rows,list) and 1<=len(rows)<=5 and all(isinstance(x,dict)
        and x.get("profile")==role and isinstance(x.get("url"),str)
        and isinstance(x.get("excerpt"),str) and bool(x["excerpt"].strip())
        and isinstance(x.get("engines"),list) for x in rows)
        and any(engine in x["engines"] for x in rows))

def live_gate(c,values,report):
    user="profile_lookup_"+secrets.token_hex(8)
    checks=report["checks"]
    for role,category,query,engine,fn in (
        ("private","wiki","FreeBSD","wikipedia",lambda r:local.client(local.MODEL,"execute",r,user)),
        ("tor","science","distributed storage systems","arxiv",lambda r:tls_model(values,user,r))):
        start=time.monotonic()
        result=fn({"operation":"quick_lookup","profile":role,"category":category,"query":query,"language":"en","max_results":5,"fetch_top":0})
        report["probes"][role+"_lookup"]={"status":result.get("status"),"profile":result.get("profile"),
            "evidence":len(result.get("evidence",[])),"elapsed_ms":round((time.monotonic()-start)*1000),
            "error":result.get("error"),"engine_failures":result.get("engine_failures",[])}
        checks[role+"_lookup"]=lookup_ok(result,role,engine)
        p.require(checks[role+"_lookup"],"profile_lookup_incomplete")
        for op,extra in (("fetch",{"url":"https://www.rfc-editor.org/rfc/rfc2606.html"}),
                         ("quick_lookup",{"query":"FreeBSD","fetch_top":1})):
            result=local.client(local.MODEL,"execute",{"profile":role,"operation":op}|extra,user)
            checks[role+"_"+op+"_denied"]=result.get("status") in ("blocked","unsupported") and result.get("profile")==role
    q={"operation":"quick_lookup","profile":"standard","category":"wiki","query":"FreeBSD","fetch_top":0,"max_results":5}
    r=local.client(local.MODEL,"execute",q,user+"_standard")
    checks["standard_lookup"]=r.get("status") in ("ok","partial","ambiguous") and r.get("profile")=="standard" and bool(r.get("evidence"))
    product.static_gate(values,report)
    checks["local_service_isolation"]=local.service_check(local.load_install(report["revision"])[0])
    checks["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(checks.values()),"profile_lookup_acceptance_failed")

def restore(c,rev,path,values,old_c003,before,inv,report):
    old,new=load(path,rev,before,inv)
    for checkout in (p.LOCAL,p.REMOTE):
        head=m.git(checkout,"rev-parse","HEAD")
        p.require(head in (OLD,rev),"unrelated_revision")
        p.clean_repo(checkout,head)
    validate_known_state(product.read_files(c),old,new)
    p.require(product.invariants(c)==inv,"unrelated_runtime_changed")
    product.freeze(c)
    with c.lock():
        prior.switch(c,OLD,new,old,inv)
    local.load_install(OLD)
    remote.load_install(OLD,old_c003,old["ingress"])
    m.operator_gate({})
    product.resume(c)
    prior.q.check_install(c,OLD,values,old_c003,old,inv)
    with c.lock():
        p.require(seal_matches(c,admission(old)),"profile_runtime_unverified")
    report["rollback_checks"]={"restored_profile_seal":True,"restored_exact_install":True}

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
            restore(c,rev,path,values,old_c003,before,inv,report)
            report["status"]="rolled_back"
            return
        if action=="verify":
            _,after=load(path,rev,before,inv)
            prior.q.check_install(c,rev,values,old_c003,after,inv)
            with c.lock():
                p.require(seal_matches(c,admission(after)),"profile_runtime_unverified")
            report["status"]="verified"
            return
        prior.q.check_install(c,OLD,values,old_c003,before,inv)
        after=transition(before,rev)
        with c.lock():
            p.require(seal_matches(c,admission(before)),"profile_runtime_unverified")
            if action=="apply":
                # One benign same-response comparison; this is observational,
                # not a reason to require a second provider call or retry.
                label,q,lang,target=quality.CASES[0]
                try:
                    report["bing_quality"]=quality.probe(c,"tor",q,lang,target)
                except (ValueError,RuntimeError,OSError) as exc:
                    report["bing_quality"]={"status":"unavailable","error_type":type(exc).__name__}
                p.require(seal_matches(c,admission(before)),"profile_runtime_unverified")
        report["checks"]["accepted_baseline"]=True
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
            p.require(product.read_files(c)==before and seal_matches(c,admission(before)),"profile_runtime_unverified")
            mutated=True
            prior.switch(c,rev,before,after,inv)
        stage="operator_gate"
        local.load_install(rev)
        remote.load_install(rev,old_c003,after["ingress"])
        m.operator_gate(report)
        product.resume(c)
        frozen=False
        stage="acceptance"
        live_gate(c,values,report)
        stage="postflight"
        prior.q.check_install(c,rev,values,old_c003,after,inv)
        with c.lock():
            p.require(seal_matches(c,admission(after)),"profile_runtime_unverified")
        report["checks"]["seal_current"]=True
        report["status"]="profile_lookup_ready_native_update_pending"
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
    report={"checkpoint":"C004ProfileQualityMigration","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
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
    return 0 if report["status"] in ("inspection_ready","verified","rolled_back","profile_lookup_ready_native_update_pending") else 1

if __name__=="__main__":
    sys.exit(main())

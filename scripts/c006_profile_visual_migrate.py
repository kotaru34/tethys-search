#!/usr/bin/env python3
"""Revision-only C006 visual activation from accepted C007 document lookup."""
import argparse
import base64
import http.client
import ssl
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
import c007_profile_document_migrate as doc
import c005_profile_fetch_migrate as fetch
import c004_profile_quality_migrate as quality
import c006_c007_product_migrate as product
from c006_c007_product_migrate import p,m,batch,local,remote
from tethys_quality.profile_visual_migration import OLD,transition
from tethys_quality.profile_fetch_migration import C005_NEW
from tethys_quality.profile_search import seal_matches
from tethys_quality.product_migration import FILES,validate_known_state

ROOT=batch.ROOT
REQUIRED={"accepted_baseline","family_anonymous_denied","family_cross_origin_denied","local_service_isolation",
    "native_proxy_paths_denied","no_guard_fault","private_document_lookup","seal_current","tor_document_lookup"}
RUNTIME={"src/tethys_quality/profile_search.py","src/tethys_quality/profile_visual_runtime.py",
    "src/tethys_quality/profile_visual_migration.py","src/tethys_evidence/gateway_backend.py",
    "src/tethys_evidence/gateway_contract.py","src/tethys_evidence/gateway_dispatch.py",
    "src/tethys_evidence/gateway_local.py","src/tethys_evidence/gateway_service.py",
    "src/tethys_evidence/upload.py","src/tethys_evidence/visual_transport.py",
    "src/tethys_remote/client.py","src/tethys_remote/search_web.py","src/tethys_remote/harness.py",
    "scripts/c006_c007.py","scripts/c006_profile_visual_migrate.py","scripts/build_owui_tool.py",
    "deploy/open-webui/native_adapter.py","deploy/open-webui/registry_check.py"}

# Fixed public fixtures reused from the accepted C006 provider trials.
FIXTURES=(
    ("yandex_cbir","visual_similarity","https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg"),
    ("iqdb","visual_similarity","https://raw.githubusercontent.com/kitUIN/PicImageSearch/784713e546273a09aae4b247a8b6f798825efafa/demo/images/test01.jpg"),
    ("trace.moe","anime_scene","https://images.plurk.com/32B15UXxymfSMwKGTObY5e.jpg"),
)

def directory(rev):
    p.require(re.fullmatch(r"[a-f0-9]{40}",rev) is not None,"invalid_revision")
    return product.STATE/("C006ProfileVisual-"+rev[:12]+"-state")

def revisions(rev):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.clean_repo(ROOT,rev)
    p.source_access(ROOT)
    p.require(not m.git(ROOT,"diff","--name-only",C005_NEW,rev,"--",*m.PARITY),"c005_source_parity")
    changes=set(m.git(ROOT,"diff","--name-only",OLD,rev).splitlines())
    p.require("scripts/c006_profile_visual_migrate.py" in changes and all(x in RUNTIME or x in ("README.md","CHECKPOINT.md") or x.startswith(("docs/","tests/",".github/workflows/")) for x in changes),"profile_visual_scope")
    p.clean_repo(m.C005,C005_NEW)

def accepted(c):
    values,old_c003,inv,older,receipt,meta,candidate=doc.accepted(c)
    path=doc.directory(OLD)
    _,before=doc.load(path,OLD,older,inv)
    r=json.loads(remote.inspect.read(path/"result.json",65536))
    checks=r.get("checks",{})
    p.require(r.get("revision")==OLD and r.get("status")=="profile_document_lookup_ready_native_update_pending"
        and set(checks)==REQUIRED and all(v is True for v in checks.values()),"accepted_document_receipt")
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

# The previous activation uses the same fixed files, services and rollback
# operations. Reuse its switch and installed-state verification.
switch=doc.switch
installed=doc.installed

def tls_consent(values,user,action,row):
    host=values[0]
    ctx=ssl.create_default_context(cafile=str(remote.STATE/"ca.pem"))
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    password=remote.credentials()["consent"]
    conn=http.client.HTTPSConnection(host,18444,timeout=385,context=ctx,source_address=("127.0.0.1",0))
    try:
        headers={"Host":host,"Content-Type":"application/json","Connection":"close",
                 "Authorization":"Basic "+base64.b64encode(("c008-consent:"+password).encode()).decode()}
        conn.request("POST","/v1/consent",body=p.canonical({"action":action,"user":user,"chat":"fixture","request":row}),headers=headers)
        res=conn.getresponse()
        raw=res.read(256*1024+1)
        p.require(res.status==200 and len(raw)<=256*1024,"profile_tls_response")
        return json.loads(raw)
    finally:
        conn.close()

def observe(role,provider,result):
    if not isinstance(result,dict):
        result={}
    rows=result.get("providers",[])
    matches=result.get("matches",[])
    sources=result.get("source_evidence",[])
    status=result.get("status")
    if provider=="trace.moe":
        provider_seen=result.get("provider")==provider
        http=result.get("http_status")
    else:
        provider_seen=isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict) and rows[0].get("provider")==provider
        http=rows[0].get("http_status") if provider_seen else None
        # Some successful parsers do not populate the top-level HTTP status.
    scope=result.get("profile")==role and isinstance(matches,list) and isinstance(sources,list)
    refs=matches+sources if scope else []
    if provider=="trace.moe":
        valid=all(isinstance(x,dict) and x.get("provider")==provider and type(x.get("anilist_id")) is int and isinstance(x.get("source_url"),str) for x in refs)
    else:
        valid=all(isinstance(x,dict) and isinstance(x.get("source_url"),str)
            and x.get("identity_verified") is False
            and (x.get("provider")==provider or isinstance(x.get("evidence"),list) and bool(x["evidence"]) and all(isinstance(e,dict) and e.get("provider")==provider for e in x["evidence"])) for x in refs)
    content=scope and provider_seen and valid and bool(refs) and status in ("ok","partial")
    observed=scope and provider_seen and valid and (content or type(http) is int and 100<=http<=599)
    return {"profile":result.get("profile"),"provider":provider,"status":status,"error":result.get("error"),
            "stage":result.get("stage"),"http_status":http,"matches":len(matches) if isinstance(matches,list) else 0,
            "source_evidence":len(sources) if isinstance(sources,list) else 0,
            "scope_observed":scope and valid,"provider_observed":observed,"content_observed":content}

def live(c,values,report):
    for role in ("private","tor"):
        user="profile_visual_"+secrets.token_hex(8)
        consent=(lambda action,r:local.client(local.CONSENT,action,r,user)) if role=="private" else (lambda action,r:tls_consent(values,user,action,r))
        model=(lambda r:local.client(local.MODEL,"execute",r,user)) if role=="private" else (lambda r:quality.tls_model(values,user,r))
        observations=[]
        for provider,mode,url in FIXTURES:
            req={"profile":role,"url":url,"mode":mode,"providers":[provider]}
            grant=consent("url_grant",req)
            p.require(grant.get("status")=="ok" and grant.get("profile")==role and isinstance(grant.get("consent_id"),str),"profile_visual_grant_failed")
            row=req|{"operation":"reverse_image","consent_id":grant["consent_id"],"max_results":3}
            start=time.monotonic()
            result=model(row)
            probe=observe(role,provider,result)
            probe["elapsed_ms"]=round((time.monotonic()-start)*1000)
            report["probes"][role+"_"+provider]=probe
            observations.append(probe)
        report["checks"][role+"_visual_scope"]=all(x["scope_observed"] for x in observations)
        report["checks"][role+"_provider_observed"]=any(x["provider_observed"] for x in observations)
        # A non-image marker is sufficient for the vault lifecycle check;
        # never execute or upload it. The actual image parser is tested in CI.
        a=consent("attachment_add",{"profile":role,"mime":"image/png","data_b64":base64.b64encode(b"vault-lifecycle-fixture").decode()})
        p.require(a.get("status")=="ok" and a.get("profile")==role and isinstance(a.get("attachment_id"),str),"profile_visual_attachment_failed")
        aid=a["attachment_id"]
        try:
            g=consent("attachment_grant",{"profile":role,"attachment_id":aid,"mode":"duplicate","providers":["yandex_cbir"]})
            report["checks"][role+"_attachment_grant"]=g.get("status")=="ok" and g.get("profile")==role and isinstance(g.get("consent_id"),str)
        finally:
            removed=consent("attachment_remove",{"profile":role,"attachment_id":aid})
            report["checks"][role+"_attachment_removed"]=removed.get("status")=="ok" and removed.get("profile")==role
    product.static_gate(values,report)
    report["checks"]["local_service_isolation"]=local.service_check(local.load_install(report["revision"])[0])
    report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(report["checks"].values()),"profile_visual_acceptance")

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
        report["status"]="profile_visual_ready_native_update_pending" if all(x["content_observed"] for x in report["probes"].values()) else "profile_visual_ready_provider_review"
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
    report={"checkpoint":"C006ProfileVisual","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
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
    return 0 if report["status"] in ("inspection_ready","verified","rolled_back","profile_visual_ready_native_update_pending","profile_visual_ready_provider_review") else 1

if __name__=="__main__":
    sys.exit(main())

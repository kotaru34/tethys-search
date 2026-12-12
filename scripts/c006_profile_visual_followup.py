#!/usr/bin/env python3
"""One public attachment trial per profile on the already accepted C006 runtime."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import time
import c006_profile_visual_migrate as visual
from c006_c007_product_migrate import p,m,batch,local,remote
from tethys_quality.profile_search import seal_matches
import c006_c007_product_migrate as product
import c004_profile_quality_migrate as quality

LIVE="5320c38dd47a165ac7983edc4df896b115580883"
ROOT=batch.ROOT
FIXTURE="https://live.staticflickr.com/65535/49126638208_54b49566d0_o.jpg"
EXPECTED={"accepted_baseline","family_anonymous_denied","family_cross_origin_denied",
    "local_service_isolation","native_proxy_paths_denied","no_guard_fault","seal_current",
    "private_attachment_grant","private_attachment_removed","private_provider_observed","private_visual_scope",
    "tor_attachment_grant","tor_attachment_removed","tor_provider_observed","tor_visual_scope"}
STATUSES={"ok","partial","no_results","blocked","rate_limited","unavailable","unsupported","invalid_request"}

def safe_code(value):
    return value if isinstance(value,str) and re.fullmatch(r"[a-z][a-z0-9_]{1,79}",value) else None

def safe_status(value):
    return value if isinstance(value,str) and value in STATUSES else "unavailable"

def safe_http(value):
    return value if type(value) is int and 100<=value<=599 else None

def attachment_trial(role,acquire,consent,model):
    """The sole external image source is the alternate licensed fixture.
    Never retry a provider or publish the image, attachment handle or results.
    """
    t=time.monotonic()
    report={"profile":role,"provider":"yandex_cbir","input":"attachment",
            "image_acquired":False,"attachment_added":False,"attachment_granted":False,
            "attachment_removed":False,"provider_observed":False,"content_observed":False,
            "scope_observed":False,"provider_attempted":False}
    acquired=acquire({"operation":"fetch_public_image","url":FIXTURE})
    report["acquisition"]={"status":safe_status(acquired.get("status")),
        "http_status":safe_http(acquired.get("http_status")),"error":safe_code(acquired.get("error"))}
    if acquired.get("status")!="ok":
        report["elapsed_ms"]=round((time.monotonic()-t)*1000)
        return report
    data=acquired.get("data_b64")
    mime=acquired.get("mime")
    count=acquired.get("bytes")
    p.require(isinstance(data,str) and 1<=len(data)<=4*((2*1024*1024+2)//3)
        and mime in ("image/jpeg","image/png","image/webp")
        and type(count) is int and 1<=count<=2*1024*1024,"public_fixture_response")
    report["image_acquired"]=True
    report["acquisition"]["bytes"]=count
    a=consent("attachment_add",{"profile":role,"mime":mime,"data_b64":data})
    aid=a.get("attachment_id")
    p.require(a.get("status")=="ok" and a.get("profile")==role and isinstance(aid,str),"profile_visual_attachment_failed")
    report["attachment_added"]=True
    try:
        req={"profile":role,"attachment_id":aid,"mode":"visual_similarity","providers":["yandex_cbir"]}
        grant=consent("attachment_grant",req)
        p.require(grant.get("status")=="ok" and grant.get("profile")==role and isinstance(grant.get("consent_id"),str),"profile_visual_grant_failed")
        report["attachment_granted"]=True
        report["provider_attempted"]=True
        result=model(req|{"operation":"reverse_image","consent_id":grant["consent_id"],"max_results":3})
        observation=visual.observe(role,"yandex_cbir",result)
        report.update({k:observation[k] for k in ("scope_observed","provider_observed","content_observed","matches","source_evidence")})
        report.update(status=safe_status(observation["status"]),error=safe_code(observation["error"]),
                      stage=safe_code(observation["stage"]),http_status=safe_http(observation["http_status"]))
    finally:
        removed=consent("attachment_remove",{"profile":role,"attachment_id":aid})
        report["attachment_removed"]=removed.get("status")=="ok" and removed.get("profile")==role
    report["elapsed_ms"]=round((time.monotonic()-t)*1000)
    return report

def run(rev,report):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.clean_repo(ROOT,rev)
    changed=set(m.git(ROOT,"diff","--name-only",LIVE,rev).splitlines())
    p.require("scripts/c006_profile_visual_followup.py" in changed and all(
        x in ("README.md","CHECKPOINT.md","scripts/c006_profile_visual_followup.py") or x.startswith(("docs/","tests/")) for x in changed),"followup_scope")
    c=batch.trusted_candidate(rev)
    values,old_c003,inv,before,receipt,meta,candidate=visual.accepted(c)
    path=visual.directory(LIVE)
    _,data=visual.load(path,LIVE,before,inv)
    r=json.loads(remote.inspect.read(path/"result.json",65536))
    checks=r.get("checks",{})
    p.require(r.get("revision")==LIVE and r.get("status") in ("profile_visual_ready_provider_review","profile_visual_ready_native_update_pending")
        and set(checks)==EXPECTED and all(v is True for v in checks.values()),"accepted_visual_receipt")
    visual.installed(c,LIVE,values,old_c003,data,receipt,inv,meta,candidate)
    report["checks"]["accepted_baseline"]=True
    admission=quality.admission(data)
    # Use the deployed worker source; candidate differs only in this operator
    # script, tests and documentation. No deployed checkout is modified.
    batch.operator.ROOT=p.LOCAL
    for role in ("private","tor"):
        user="visual_attachment_"+secrets.token_hex(8)
        def acquire(row):
            with c.lock():
                return batch.operator.profile_visual_network(row,role,admission)
        consent=(lambda action,row:local.client(local.CONSENT,action,row,user)) if role=="private" else (lambda action,row:visual.tls_consent(values,user,action,row))
        model=(lambda row:local.client(local.MODEL,"execute",row,user)) if role=="private" else (lambda row:quality.tls_model(values,user,row))
        probe=attachment_trial(role,acquire,consent,model)
        report["probes"][role]=probe
        if probe["image_acquired"]:
            p.require(probe["attachment_added"] and probe["attachment_granted"] and probe["attachment_removed"] and probe["scope_observed"],"attachment_contract_failed")
    visual.installed(c,LIVE,values,old_c003,data,receipt,inv,meta,candidate)
    report["checks"]["seal_current"]=True
    report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(report["checks"].values()),"profile_runtime_unverified")
    report["status"]="profile_visual_attachment_ready" if all(x["content_observed"] for x in report["probes"].values()) else "profile_visual_provider_review"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C006ProfileVisualFollowup","revision":args.revision,"installed_revision":LIVE,
            "status":"review_failed","checks":{},"probes":{}}
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        fd=os.open(product.LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(args.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)):
            report["error"]=safe_code(str(exc))
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("profile_visual_attachment_ready","profile_visual_provider_review") else 1

if __name__=="__main__":
    sys.exit(main())

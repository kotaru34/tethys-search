#!/usr/bin/env python3
"""Read-only bounded C009 baseline and Lens schema observation, public fixtures only."""
import argparse
import concurrent.futures
import json
import os
import secrets
import sys
import time
import traceback
from pathlib import Path
import c006_c007_q_batch as batch
import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
import c006_c007_gateway_install as local
from tethys_quality.browser_audit import html_audit
from tethys_quality.extended_trial import visual_summary
from tethys_quality.resource_audit import snapshot

ACCEPTED=("2509ec1787a7e2960463b2c19bc83e3a32815359","58483368b8017d904488730ffca68edf3618bc1f")

def health(report):
    user="q18_"+secrets.token_hex(8)
    def browser():
        start=time.monotonic()
        code,mime,raw=batch.baseline_request("/search",{"q":"FRRouting BGP tutorial","categories":"general","format":"html","language":"en"},timeout=25)
        return {"elapsed_ms":round((time.monotonic()-start)*1000),"http_status":code,"html_bytes":len(raw),
                "html_ok":code==200 and mime=="text/html" and bool(raw),
                "markup":html_audit(raw,"http://127.0.0.1:8080/") if mime=="text/html" else None}
    def model():
        start=time.monotonic()
        row=local.client(local.MODEL,"execute",{"operation":"quick_lookup","profile":"standard","query":"FreeBSD operating system","category":"standard","fetch_top":0,"max_results":5},user)
        return {"elapsed_ms":round((time.monotonic()-start)*1000),
                **{k:row[k] for k in ("status","lookup_ms","lookup_mode","blocked_engines") if k in row},
                "evidence":len(row.get("evidence",[]))}
    report["resources"]={"before":snapshot()}
    start=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        a,b=pool.submit(browser),pool.submit(model)
        report["browser"],report["model"]=a.result(),b.result()
    report["parallel_elapsed_ms"]=round((time.monotonic()-start)*1000)
    report["resources"]["after"]=snapshot()
    report["checks"]["html_loopback"]=report["browser"]["html_ok"]
    report["checks"]["model_lookup"]=report["model"]["status"] in ("ok","partial","ambiguous") and report["model"]["evidence"]>0
    report["scope"]="two_public_parallel_requests_loopback_not_external_browser_or_load_test"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--accepted-revision",choices=ACCEPTED,required=True)
    parser.add_argument("--part",choices=("health","lens"),required=True)
    a=parser.parse_args()
    report={"checkpoint":"C009Q18","revision":a.revision,"accepted_revision":a.accepted_revision,"part":a.part,"status":"candidate_failed","checks":{}}
    c=None
    before=None
    try:
        os.umask(0o077)
        m.revisions(a.revision)
        c=batch.trusted_candidate(a.revision)
        p.clean_repo(p.LOCAL,a.accepted_revision)
        p.clean_repo(p.REMOTE,p.REMOTE_REV)
        p.idle(c)
        local.load_install(a.accepted_revision)
        before=m.invariants(c)
        if a.part=="health":
            health(report)
        else:
            result=batch.lens_probe(c)
            report["lens"]=visual_summary(result)
            report["checks"]["lens_negative_checks"]=result["negative_checks"]
        report["status"]="candidate_review_required"
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        report["frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-3:]]
    finally:
        if c is not None:
            try:
                report["checks"]["production_unchanged"]=before is not None and m.invariants(c)==before
                report["checks"]["c005_after"]=batch.verify_c005()
                report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
                p.clean_repo(p.LOCAL,a.accepted_revision)
                p.clean_repo(p.REMOTE,p.REMOTE_REV)
                local.load_install(a.accepted_revision)
                report["checks"]["accepted_revisions"]=True
            except Exception:
                report["checks"]["postflight"]=False
        if not all(report["checks"].values()):
            report["status"]="candidate_failed"
    print(json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="candidate_review_required" else 1

if __name__=="__main__":
    sys.exit(main())

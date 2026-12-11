#!/usr/bin/env python3
"""Fixed public Standard thumbnail trial in the reviewed candidate checkout.

No production checkout switch, settings edit, new listener, provider upload,
or export of URLs/HTML/image bytes. Transient workers use existing C005
runtime and lock; run at an operator-selected idle maintenance window.
"""
import base64
from collections import Counter
import json
import os
import re
import sys
import subprocess
import time
import argparse

import c006_c007_q_batch as batch
import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
from tethys_quality.thumbnail_coverage import audit_results,ENGINES
from tethys_quality.resource_audit import ResourceSampler
from tethys_quality.provider_health import failures
import c006_c007_remote_install as remote
from tethys_evidence.thumbnail import MAX_JPEG,acquisition_detail

FIXTURE="https://upload.wikimedia.org/wikipedia/commons/4/47/Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg"
QUERIES=(("public_object","Nalgene wide mouth water bottle","en"),("public_landmark","Brandenburger Tor","de"))
ERRORS={"thumbnail_not_admitted","thumbnail_acquisition","thumbnail_normalization","thumbnail_failed","c005_busy"}

def diagnostic():
    # Keep the independent CLI's test-path setup out of this process.
    # Same sanitized local receipt as the migration's cse_before gate.
    try:
        r=m.command("/usr/bin/python3","-B",str(batch.ROOT/"scripts/c003_cse_diagnostics.py"),timeout=25,check=False)
        if r.returncode in (0,1) and 1<=len(r.stdout)<=65536:
            result=json.loads(r.stdout)
            if isinstance(result,dict) and result.get("checkpoint")=="C003-cse-diagnostics":
                return result
    except (OSError,ValueError,TypeError,RuntimeError,subprocess.SubprocessError):
        pass
    return {"status":"unavailable","error":"diagnostic_protocol"}

def coverage_summary(searches):
    result={}
    for engine in (*ENGINES,"other","all"):
        counts=Counter()
        cases=0
        for row in searches:
            fields=row.get("audit",{}).get("coverage",{}).get(engine,{}).get("effective_thumbnail",{})
            if fields:
                counts.update(fields)
                cases+=1
        total=sum(counts.values())
        result[engine]={"samples":total,"cases_with_samples":cases,"syntax_admitted":counts["syntax_admitted"],
                        "syntax_admitted_percent":round(100*counts["syntax_admitted"]/total,1) if total else None,
                        "classes":dict(sorted(counts.items()))}
    return result

def observe(request,operator,clock=time.monotonic):
    report={"searches":[],"thumbnail":{},"scope":"fixed_public_queries_and_one_raster_no_browser_HAR"}
    for label,q,lang in QUERIES:
        start=clock()
        row={"case":label,"status":"unavailable"}
        try:
            code,mime,raw=request("/search",{"q":q,"categories":"images","format":"json","language":lang},timeout=25)
            if code!=200 or mime!="application/json":
                raise ValueError("coverage_response")
            obj=json.loads(raw)
            row.update(status="observed",audit=audit_results(obj))
            # Only aggregate counts, no upstream messages or raw engine data.
            errors=obj.get("unresponsive_engines")
            row["unresponsive_count"]=min(len(errors),200) if isinstance(errors,list) else None
            row["image_engine_failures"]=failures(errors,ENGINES)
        except (OSError,ValueError,TypeError,RecursionError):
            pass
        row["elapsed_ms"]=round((clock()-start)*1000)
        report["searches"].append(row)
    start=clock()
    row={"operation":"thumbnail_live","profile":"standard","url":FIXTURE}
    r=operator(row)
    thumb={"status":"unavailable","elapsed_ms":round((clock()-start)*1000)}
    if isinstance(r,dict):
        if r.get("status") in ("unavailable","blocked","rate_limited"):
            thumb["status"]=r["status"]
            if r.get("error") in ERRORS:
                thumb["error"]=r["error"]
            if r.get("error")=="thumbnail_acquisition":
                thumb.update(acquisition_detail(r))
        if r.get("status")=="ok":
            data=r.get("data_b64")
            if isinstance(data,str) and 1<=len(data)<=4*((MAX_JPEG+2)//3):
                try:
                    raw=base64.b64decode(data,validate=True)
                    if 1<=len(raw)<=MAX_JPEG and r.get("bytes")==len(raw) and r.get("mime")=="image/jpeg" and raw.startswith(b"\xff\xd8") and raw.endswith(b"\xff\xd9"):
                        thumb.update(status="ok",bytes=len(raw),mime="image/jpeg")
                        ttl=r.get("cache_ttl_seconds")
                        if type(ttl) is int and 0<=ttl<=60:
                            thumb["cache_ttl_seconds"]=ttl
                except ValueError:
                    pass
    report["thumbnail"]=thumb
    report["coverage_summary"]=coverage_summary(report["searches"])
    report["syntactic_samples_present"]=report["coverage_summary"]["all"]["samples"]>0
    report["both_target_engines_observed"]=all(report["coverage_summary"][name]["samples"]>0 for name in ENGINES)
    report["both_searches_observed"]=all(row["status"]=="observed" for row in report["searches"])
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C003ThumbnailProbe","revision":args.revision,"status":"failed","route_enabled":False}
    try:
        os.umask(0o077)
        m.revisions(args.revision)
        c=batch.trusted_candidate(args.revision)
        p.idle(c)
        before=m.invariants(c)
        firewall_before=remote.firewall_snapshot()
        report["cse_before"]=diagnostic()
        available_before=c.mem_available()
        # The two loopback queries and the single worker call share one
        # reviewed maintenance window, but never nest the operator flock.
        sampler=ResourceSampler(interval=0.5,max_samples=800)
        try:
            with sampler:
                report.update(observe(batch.baseline_request,batch.operator.run_locked))
        finally:
            report["sampled_resources"]=sampler.result
        p.idle(c)
        m.verified_c005(m.NEW_C005)
        p.require(m.invariants(c)==before,"runtime_invariant_drift")
        p.require(remote.firewall_snapshot()==firewall_before,"firewall_drift")
        report["cse_after"]=diagnostic()
        report["checks"]={"unchanged_runtime":True,"unchanged_firewall":True,"c005_verified":True,"idle_after":True}
        report["available_ram_mib"]={"before":available_before,"after":c.mem_available()}
        report["status"]="observed" if report["both_searches_observed"] and report["both_target_engines_observed"] and report["thumbnail"]["status"]=="ok" else "partial_observation"
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="observed" else 1

if __name__=="__main__":
    sys.exit(main())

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
from tethys_evidence.thumbnail_policy import thumbnail_target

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

def candidate_summary(searches):
    result={}
    for engine in (*ENGINES,"other","all"):
        counts=Counter()
        for row in searches:
            counts.update(row.get("audit",{}).get("candidate_thumbnail_classes",{}).get(engine,{}))
        total=sum(counts.values())
        admitted=sum(counts[k] for k in ("direct","bing_cdn","google_cdn"))
        result[engine]={"samples":total,"admitted":admitted,
                        "admitted_percent":round(100*admitted/total,1) if total else None,
                        "classes":dict(sorted(counts.items()))}
    return result

def select_cdn_samples(payload,selected):
    # Only from the fixed public image query response; match the source
    # engine and validated CDN shape. One sample per provider, no retries.
    for row in payload["results"][:200]:
        if not isinstance(row,dict):
            continue
        engines=row.get("engines",[])
        if not isinstance(engines,list):
            engines=[]
        raw=row.get("thumbnail_src") or row.get("img_src")
        if isinstance(raw,str) and raw.startswith("//"):
            raw="https:"+raw
        try:
            url,kind=thumbnail_target(raw)
        except (ValueError,TypeError):
            continue
        engine={"bing_cdn":"bing images","google_cdn":"google cse images"}.get(kind)
        if engine is not None and kind not in selected and (engine in engines or row.get("engine")==engine):
            selected[kind]=url

def raster_probe(operator,url,clock):
    start=clock()
    row={"operation":"thumbnail_live","profile":"standard","url":url}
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
                    if 1<=len(raw)<=MAX_JPEG and r.get("bytes")==len(raw) and r.get("mime")=="image/jpeg" and raw.startswith(b"\\xff\\xd8") and raw.endswith(b"\\xff\\xd9"):
                        thumb.update(status="ok",bytes=len(raw),mime="image/jpeg")
                        ttl=r.get("cache_ttl_seconds")
                        if type(ttl) is int and 0<=ttl<=60:
                            thumb["cache_ttl_seconds"]=ttl
                except ValueError:
                    pass
    return thumb

def observe(request,operator,clock=time.monotonic,*,cdn_samples=False):
    report={"searches":[],"scope":"fixed_public_queries_and_cdn_rasters_no_browser_HAR" if cdn_samples else "fixed_public_queries_and_one_raster_no_browser_HAR"}
    selected={}
    for label,q,lang in QUERIES:
        start=clock()
        row={"case":label,"status":"unavailable"}
        try:
            code,mime,raw=request("/search",{"q":q,"categories":"images","format":"json","language":lang},timeout=25)
            if code!=200 or mime!="application/json":
                raise ValueError("coverage_response")
            obj=json.loads(raw)
            row.update(status="observed",audit=audit_results(obj))
            errors=obj.get("unresponsive_engines")
            row["unresponsive_count"]=min(len(errors),200) if isinstance(errors,list) else None
            row["image_engine_failures"]=failures(errors,ENGINES)
            if cdn_samples:
                select_cdn_samples(obj,selected)
        except (OSError,ValueError,TypeError,RecursionError):
            pass
        row["elapsed_ms"]=round((clock()-start)*1000)
        report["searches"].append(row)
    if cdn_samples:
        report["cdn_rasters"]={}
        for kind in ("bing_cdn","google_cdn"):
            report["cdn_rasters"][kind]=raster_probe(operator,selected[kind],clock) if kind in selected else {"status":"not_sampled","error":"no_admitted_provider_url"}
        report["raster_attempts"]=len(selected)
    else:
        report["thumbnail"]=raster_probe(operator,FIXTURE,clock)
    report["candidate_coverage"]=candidate_summary(report["searches"])
    report["coverage_summary"]=coverage_summary(report["searches"])
    report["syntactic_samples_present"]=report["coverage_summary"]["all"]["samples"]>0
    report["both_target_engines_observed"]=all(report["coverage_summary"][name]["samples"]>0 for name in ENGINES)
    report["both_searches_observed"]=all(row["status"]=="observed" for row in report["searches"])
    return report

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--cdn-samples",action="store_true",help="Sample one validated result per CDN instead of the Wikimedia fixture")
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
                report.update(observe(batch.baseline_request,batch.operator.run_locked,cdn_samples=args.cdn_samples))
        finally:
            report["sampled_resources"]=sampler.result
        p.idle(c)
        m.verified_c005(m.NEW_C005)
        p.require(m.invariants(c)==before,"runtime_invariant_drift")
        p.require(remote.firewall_snapshot()==firewall_before,"firewall_drift")
        report["cse_after"]=diagnostic()
        report["checks"]={"unchanged_runtime":True,"unchanged_firewall":True,"c005_verified":True,"idle_after":True}
        report["available_ram_mib"]={"before":available_before,"after":c.mem_available()}
        raster_ok=all(row["status"]=="ok" for row in report["cdn_rasters"].values()) if args.cdn_samples else report["thumbnail"]["status"]=="ok"
        report["status"]="observed" if report["both_searches_observed"] and report["both_target_engines_observed"] and raster_ok else "partial_observation"
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="observed" else 1

if __name__=="__main__":
    sys.exit(main())

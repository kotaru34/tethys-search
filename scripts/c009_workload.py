#!/usr/bin/env python3
"""C009 extended workload and isolated revision recovery rehearsal.
No runtime update, provider image upload, restart or live rollback.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import threading
import time
import c009_acceptance as a
from c006_c007_product_migrate import p,batch,local
import c006_c007_product_migrate as product
from c006_c007_smoke import pdf_fixture
from tethys_quality.final_acceptance import sufficient_start,resource_summary,search_observation,probe_passed
from tethys_quality.acceptance_workload import (
    WAVES,INTERVAL_SECONDS,WINDOW_SECONDS,USER_LIMIT,budget,cache_observation,
    rate_observation,resource_safe,workload_complete,restore_rehearsal)

# No repeated upstream query on provider failure. One public request per lane
# per wave. Use existing ordinary category, no provider-specific override.
CASES=(("Debian installation guide","FreeBSD handbook"),
       ("Python documentation pathlib","FRRouting BGP configuration"),
       ("OpenSSH manual","PostgreSQL documentation"))
def backend(query):
    code,mime,raw=batch.baseline_request("/search",{"q":query,"format":"json",
        "categories":"general","language":"en"},timeout=25)
    p.require(code==200 and mime=="application/json","standard_response")
    row=json.loads(raw)
    p.require(isinstance(row,dict) and isinstance(row.get("results"),list),"standard_schema")
    return {"status":"partial" if row["results"] and row.get("unresponsive_engines")
            else "ok" if row["results"] else "no_results","results":row["results"]}

def paired(fn1,fn2):
    barrier=threading.Barrier(2,timeout=10)
    def invoke(fn):
        barrier.wait()
        start=time.monotonic_ns()
        try:
            row=fn()
        except Exception:
            row={"status":"unavailable"}
        end=time.monotonic_ns()
        return row,search_observation(row,round((end-start)/1e6)),start,end
    with ThreadPoolExecutor(max_workers=2) as pool:
        x=pool.submit(invoke,fn1)
        y=pool.submit(invoke,fn2)
        r,s=x.result(),y.result()
    return r[1],s[0],s[1],max(r[2],s[2])<min(r[3],s[3])

def workload(report,first):
    user="c009_load_"+secrets.token_hex(8)
    def model(row):
        return local.client(local.MODEL,"execute",row,user,"fixture")
    def consent(action,row):
        return local.client(local.CONSENT,action,row,user,"fixture")
    samples=[first]
    errors=[]
    stop=threading.Event()
    pressure=threading.Event()
    def sample():
        while not stop.wait(.25):
            try:
                if len(samples)>=2048:
                    raise RuntimeError("sampling_budget")
                row=a.snapshot()
                samples.append(row)
                if not resource_safe(row,first):
                    pressure.set()
                    return
            except Exception:
                errors.append("sampling_failed")
                pressure.set()
                return
    thread=threading.Thread(target=sample)
    rows=report["waves"]
    checks=report["workload_checks"]
    thread.start()
    try:
        # Local generated PDF is reused three times; no external upload.
        r=consent("attachment_add",{"profile":"standard","mime":"application/pdf",
                    "data_b64":base64.b64encode(pdf_fixture()).decode("ascii")})
        p.require(r.get("status")=="ok" and isinstance(r.get("attachment_id"),str),"fixture_add")
        aid=r["attachment_id"]
        pdf={"operation":"pdf","profile":"standard","attachment_id":aid}
        try:
            begin=time.monotonic()
            for index,(web,tech) in enumerate(CASES):
                delay=begin+index*INTERVAL_SECONDS-time.monotonic()
                if delay>0 and pressure.wait(delay):
                    break
                if pressure.is_set() or time.monotonic()-begin>=WINDOW_SECONDS-5:
                    break
                query={"operation":"search","profile":"standard","category":"tech","language":"en",
                       "query":tech,"max_results":3}
                b,raw,g,overlap=paired(lambda:backend(web),lambda:model(query))
                expected=USER_LIMIT-(2*index+1)
                row={"wave":index+1,"backend":b,"gateway":g,"overlap":overlap,
                     "gateway_budget":budget(raw,expected) and raw.get("cache_hit") is False}
                rows.append(row)
                if not (probe_passed(b) and probe_passed(g) and overlap and row["gateway_budget"]) or pressure.is_set():
                    break
                # A partial search is not cacheable. Do not retry it for a
                # green report; later distinct waves may expose a cacheable row.
                if "cache_free" not in checks and raw.get("status")=="ok":
                    start=time.monotonic()
                    repeated=model(query)
                    checks["cache_free"]=cache_observation(raw,repeated,expected)
                    report["cache_probe"]={"status":repeated.get("status") if repeated.get("status") in ("ok","partial","rate_limited","unavailable") else "other",
                        "cache_hit":repeated.get("cache_hit") is True,"elapsed_ms":round((time.monotonic()-start)*1000)}
                    if not checks["cache_free"]:
                        break
                if pressure.is_set():
                    break
                start=time.monotonic()
                result=model(pdf)
                row.update(pdf_ok=result.get("status")=="ok" and result.get("page_count")==1,
                           pdf_budget=budget(result,expected-1),pdf_elapsed_ms=round((time.monotonic()-start)*1000))
                if not row["pdf_ok"] or not row["pdf_budget"] or pressure.is_set():
                    break
            checks["three_waves"]=workload_complete(rows)
            # Never deliberately overrun upstream quota. The seventh attempt
            # is a LOCAL PDF only and must be denied before backend execution.
            # If time/budget is no longer suitable, do not manufacture a pass.
            if checks["three_waves"] and not pressure.is_set() and time.monotonic()-begin<WINDOW_SECONDS-2:
                r=model(pdf)
                checks["seventh_local_denied"]=rate_observation(r)
                report["rate_probe"]={"denied":checks["seventh_local_denied"],
                    "retry_after_seconds":r["budget"]["retry_after_seconds"] if checks["seventh_local_denied"] else None}
            else:
                checks["seventh_local_denied"]=False
            report["workload_elapsed_ms"]=round((time.monotonic()-begin)*1000)
        finally:
            checks["fixture_removed"]=consent("attachment_remove",{"profile":"standard","attachment_id":aid}).get("status")=="ok"
    finally:
        stop.set()
        thread.join()
        samples.append(a.snapshot())
        report["resources"]=resource_summary(samples)
        checks["sampling_complete"]=not errors and not pressure.is_set()
        checks["cache_free"]=checks.get("cache_free",False)

def run(revision,report):
    c,values,old_c003,inv,before,after=a.prepare(revision,report)
    report["recovery_rehearsal"]=restore_rehearsal(product.STATE,before,after,a.PRODUCTION,p.atomic)
    p.require(all(report["recovery_rehearsal"].values()),"staged_recovery_failed")
    first=a.snapshot()
    report["preflight_resources"]={k:first[k] for k in ("available_ram_mib","available_disk_mib")}
    if not sufficient_start(first):
        report["status"]="insufficient_preflight_resources"
        return
    workload(report,first)
    a.q.check_install(c,a.PRODUCTION,values,old_c003,after,inv)
    report["checks"]["installed_after"]=True
    report["checks"]["runtime_unchanged"]=product.invariants(c)==inv
    complete=all(report["checks"].values()) and all(report["workload_checks"].values()) and all(report["resources"]["checks"].values())
    report["status"]="bounded_workload_and_staged_recovery_observed" if complete else "workload_incomplete"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    opt=parser.parse_args()
    report={"checkpoint":"C009WorkloadRecovery","revision":opt.revision,"production_revision":a.PRODUCTION,
            "status":"acceptance_failed","checks":{},"waves":[],"workload_checks":{},
            "provider_image_uploads":0,"scope":"three_paced_waves_local_gateway_and_direct_backend_not_saturation_or_vm_restore"}
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        fd=os.open(product.LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(opt.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="bounded_workload_and_staged_recovery_observed" else 1

if __name__=="__main__":
    sys.exit(main())

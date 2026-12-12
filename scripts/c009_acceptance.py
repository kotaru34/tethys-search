#!/usr/bin/env python3
"""C009 bounded Standard observation from a separate reviewed checkout.

No service/registry/config change, no new provider admission, no user payload.
One concurrent pair of fixed public text requests. The direct Standard backend
is not an authenticated browser session. No retries on provider failure.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import secrets
import sys
import threading
import time
import c006_c007_q_quality_migrate as q
from c006_c007_product_migrate import p,batch,local,remote
import c006_c007_product_migrate as product
from tethys_quality.final_acceptance import (
    MIB,receipt_checks,mem_available,oom_count,psi_totals,sufficient_start,
    resource_summary,search_observation,assess,REMAINING)

PRODUCTION="ef8e35ea61a2196ac3c2289f00c3f3061cfcc409"
ROOT=batch.ROOT
ALLOWED={"CHECKPOINT.md","README.md","docs/roadmap.md","docs/c009-c010-acceptance.md",
         "docs/product-release-gate.md",".github/workflows/product-release.yml",
         "scripts/c009_acceptance.py","src/tethys_quality/final_acceptance.py",
         "tests/test_c009_acceptance.py","scripts/c009_core_registry.py",
         "deploy/open-webui/registry_check.py","tests/test_c009_core_registry.py",
         "scripts/c009_workload.py","src/tethys_quality/acceptance_workload.py","tests/test_c009_workload.py",
         "scripts/c004_profile_review.py","src/tethys_quality/profile_review.py",
         "tests/test_c004_profile_review.py","docs/c004-profile-review.md",
         "scripts/c004_external_observe.py","tests/evidence/test_c004_probe_diagnostics.py",
         "scripts/c004_router_xfrm_fixture.py",".github/workflows/c004-router-xfrm.yml",
         "src/tethys_quality/profile_search.py","tests/evidence/test_profile_search_candidate.py",
         "docs/c004-profile-search-candidate.md"}

def snapshot():
    return {
        "available_ram_mib":mem_available(Path("/proc/meminfo").read_text()),
        "available_disk_mib":min(os.statvfs(path).f_bavail*os.statvfs(path).f_frsize//MIB
                                  for path in ("/",str(product.STATE),str(ROOT))),
        "oom_kill":oom_count(Path("/proc/vmstat").read_text()),
        "psi":{name:psi_totals(Path("/proc/pressure",name).read_text())
               for name in ("cpu","memory","io")},
    }

def standard_backend():
    code,mime,raw=batch.baseline_request("/search",{"q":"Debian handbook",
        "format":"json","categories":"general","language":"en"},timeout=25)
    p.require(code==200 and mime=="application/json","standard_response")
    row=json.loads(raw)
    p.require(isinstance(row,dict) and isinstance(row.get("results"),list),"standard_schema")
    # Direct SearXNG has no Tethys status. Empty results are not success.
    return {"status":"partial" if row["results"] and row.get("unresponsive_engines")
            else "ok" if row["results"] else "no_results","results":row["results"]}

def native_gateway():
    return local.client(local.MODEL,"execute",{"operation":"search","profile":"standard",
        "category":"tech","query":"FreeBSD handbook","max_results":3},
        "c009_"+secrets.token_hex(8),"fixture")

def concurrent_probes(first):
    samples=[first]
    sample_errors=[]
    stop=threading.Event()
    start=threading.Barrier(2,timeout=10)
    def sampler():
        while not stop.wait(.25):
            try:
                # Bound sampler memory even if an existing client times out.
                if len(samples)>=2048:
                    sample_errors.append("sample_budget")
                    return
                samples.append(snapshot())
            except Exception:
                sample_errors.append("sampling_failed")
                return
    def invoke(fn):
        start.wait()
        t=time.monotonic_ns()
        try:
            row=fn()
        except Exception:
            row={"status":"unavailable","results":[]}
        end=time.monotonic_ns()
        return search_observation(row,round((end-t)/1e6)),t,end
    sampler_thread=threading.Thread(target=sampler)
    sampler_thread.start()
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs={k:pool.submit(invoke,f) for k,f in
                  (("standard_backend",standard_backend),("native_gateway",native_gateway))}
            results={k:f.result() for k,f in jobs.items()}
    finally:
        stop.set()
        sampler_thread.join()
    p.require(not sample_errors,"resource_sampling_failed")
    samples.append(snapshot())
    overlap=max(v[1] for v in results.values())<min(v[2] for v in results.values())
    return {k:v[0] for k,v in results.items()},resource_summary(samples),overlap

def prepare(revision,report):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.require(re.fullmatch(r"[a-f0-9]{40}",revision) is not None,"invalid_revision")
    p.clean_repo(ROOT,revision)
    # This package must not change any deployed runtime, unit or provider code.
    changes=set(q.m.git(ROOT,"diff","--name-only",PRODUCTION,revision).splitlines())
    p.require(changes<=ALLOWED and "scripts/c009_acceptance.py" in changes,"acceptance_scope")
    c=batch.trusted_candidate(revision)
    checks=report["checks"]
    path=q.directory(PRODUCTION)
    values,old_c003,accepted_bytes=q.accepted()
    inv,before,after=q.load(path,PRODUCTION,accepted_bytes)
    receipt=json.loads(remote.inspect.read(path/"result.json",65536))
    checks.update(receipt_checks(receipt,PRODUCTION))
    p.require(all(checks.values()),"accepted_receipt_incomplete")
    # q.load verifies both complete known byte sets and the exact transition.
    # This is integrity of the existing rollback material, not restore testing.
    checks["backup_integrity"]=True
    q.check_install(c,PRODUCTION,values,old_c003,after,inv)
    checks["installed_before"]=True
    gate={"checks":{}}
    product.static_gate(values,gate)
    checks.update(gate["checks"])
    return c,values,old_c003,inv,before,after

def run(revision,report):
    c,values,old_c003,inv,before,after=prepare(revision,report)
    checks=report["checks"]
    first=snapshot()
    report["preflight_resources"]={k:first[k] for k in
                                   ("available_ram_mib","available_disk_mib")}
    if not sufficient_start(first):
        report["status"]="insufficient_preflight_resources"
        return
    report["probes"],report["resources"],report["request_intervals_overlap"]=concurrent_probes(first)
    q.check_install(c,PRODUCTION,values,old_c003,after,inv)
    checks["installed_after"]=True
    checks["runtime_unchanged"]=product.invariants(c)==inv
    report["status"]=assess(checks,report["probes"],report["resources"],
                            report["request_intervals_overlap"])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    a=parser.parse_args()
    report={"checkpoint":"C009StandardObservation","revision":a.revision,
            "production_revision":PRODUCTION,"status":"acceptance_failed","checks":{},
            "remaining":list(REMAINING),"provider_uploads":0,
            "scope":"two_fixed_public_requests_not_sustained_load_or_browser_acceptance"}
    try:
        os.umask(0o077)
        run(a.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="standard_observed_external_gates_pending" else 1

if __name__=="__main__":
    sys.exit(main())

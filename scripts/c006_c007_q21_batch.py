#!/usr/bin/env python3
"""C009 bounded backup and cache-concurrency acceptance; no live restore."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time
import traceback
import c006_c007_q_batch as batch
import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
import c006_c007_gateway_install as local
from tethys_quality.backup_audit import rehearse_bundle,private_file
from tethys_quality.resource_audit import snapshot,ResourceSampler

ACCEPTED="79bc5297caf1f2a5d30fef01f11b875c846bd562"
ROOT=Path("/var/lib/tethys-search/acceptance")
PINS=(
 ("Q14","b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193","91ac5830f71ec6d626759b8d187456ab88d2d6c3",True,False),
 ("Q14R","b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193","e49af62e8df9dff008a1dcbd87f0a6749d2d5418",True,False),
 ("Q16","e49af62e8df9dff008a1dcbd87f0a6749d2d5418","2509ec1787a7e2960463b2c19bc83e3a32815359",False,False),
 ("Q17","2509ec1787a7e2960463b2c19bc83e3a32815359","58483368b8017d904488730ffca68edf3618bc1f",False,True),
 ("Q19","58483368b8017d904488730ffca68edf3618bc1f","d356dfec7e62673217afa64a026d9eaaff0e9150",False,False),
 ("Q20","d356dfec7e62673217afa64a026d9eaaff0e9150",ACCEPTED,False,False),
)
def backup(report):
    results=report["backups"]={}
    for label,old,new,legacy,settings in PINS:
        root=ROOT/("C008"+label+"-state")
        report["current_bundle"]=label
        for rev in (old,new):
            m.command("git","-C",str(batch.ROOT),"cat-file","-e",rev+"^{commit}")
        # Q17's historical metadata has no C005 field; do not invent one.
        expected_pins=({"new_revision":new,"c005_old":m.OLD_C005,"c005_new":m.NEW_C005}
                       if legacy else {} if label=="Q17" else {"c005":m.NEW_C005})
        for rev in set(expected_pins.values()):
            m.command("git","-C",str(batch.ROOT),"cat-file","-e",rev+"^{commit}")
        with tempfile.TemporaryDirectory(prefix="tethys-restore-rehearsal-",dir="/run") as tmp:
            count=rehearse_bundle(root,Path(tmp),old,new,legacy=legacy,settings=settings,expected_pins=expected_pins)
        results[label]={"files_verified":count,"scratch_restored":count,"restored_bundle_reverified":True,"revisions_present":True}
    report.pop("current_bundle",None)
    report["checks"]["backup_integrity"]=len(results)==len(PINS)
    marker=private_file(ROOT/"C008Q14-state/backend-fault.before-recovery",0)
    report["checks"]["incident_archive_preserved"]=marker==b"operator_inflight_or_review_required\n"
    report["scope"]="scratch_byte_restore_not_live_service_or_vm_restore"

def cache(report):
    user="q21_"+secrets.token_hex(8)
    row={"operation":"quick_lookup","profile":"standard","query":"FreeBSD operating system","category":"standard","fetch_top":0,"max_results":5}
    def model():
        start=time.monotonic()
        result=local.client(local.MODEL,"execute",row,user,"cache_burst")
        return result,round((time.monotonic()-start)*1000)
    report["resources"]={"before":snapshot()}
    sampler=ResourceSampler()
    try:
        with sampler:
            warm,ms=model()
            report["warm"]={"status":warm.get("status"),"elapsed_ms":ms,"lookup_ms":warm.get("lookup_ms"),"cache_remaining_seconds":warm.get("cache_remaining_seconds")}
            p.require(warm.get("status") in ("ok","partial","ambiguous") and warm.get("evidence") and warm.get("cache_remaining_seconds",0)>=15 and warm.get("cache_hit") is False and warm.get("retrieved_at"),"cache_warm_unavailable")
            rows=[]
            start=time.monotonic()
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                for _ in range(3):
                    barrier=threading.Barrier(4,timeout=5)
                    def hit(_):
                        barrier.wait()
                        return model()
                    rows.extend(pool.map(hit,range(4)))
            times=sorted(ms for _,ms in rows)
            checks=report["checks"]
            checks["all_cache_hits"]=all(r.get("cache_hit") is True for r,_ in rows)
            checks["unchanged_evidence"]=all(r.get("evidence")==warm["evidence"] and r.get("retrieved_at")==warm.get("retrieved_at") for r,_ in rows)
            checks["unchanged_status"]=all(r.get("status")==warm["status"] for r,_ in rows)
            checks["valid_cache_ttl"]=all(0<r.get("cache_remaining_seconds",0)<=warm["cache_remaining_seconds"] for r,_ in rows)
            checks["unchanged_quota"]=all(r.get("budget",{}).get("remaining")==warm["budget"]["remaining"] for r,_ in rows)
            report["cache_burst"]={"calls":len(rows),"concurrency":4,"cache_hits":sum(r.get("cache_hit") is True for r,_ in rows),
                "min_ms":times[0],"median_ms":round((times[5]+times[6])/2),"max_ms":times[-1],"elapsed_ms":round((time.monotonic()-start)*1000)}
    finally:
        report["resources"]["sampled"]=sampler.result
        report["resources"]["after"]=snapshot()
    report["checks"]["resource_sampling_complete"]=bool(sampler.result and sampler.result.get("complete"))
    report["scope"]="one_public_warm_request_and_twelve_cached_loopback_calls_not_sustained_external_load"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--part",choices=("backup","cache"),required=True)
    args=parser.parse_args()
    report={"checkpoint":"C009Q21","revision":args.revision,"part":args.part,"status":"candidate_failed","checks":{}}
    c=None
    before=None
    try:
        os.umask(0o077)
        m.revisions(args.revision)
        c=batch.trusted_candidate(args.revision)
        p.clean_repo(p.LOCAL,ACCEPTED)
        p.clean_repo(p.REMOTE,p.REMOTE_REV)
        p.idle(c)
        local.load_install(ACCEPTED)
        before=m.invariants(c)
        (backup if args.part=="backup" else cache)(report)
        report["status"]="candidate_review_required"
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        report["frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-3:]]
    finally:
        if c is not None:
            try:
                report["checks"]["production_unchanged"]=before==m.invariants(c)
                report["checks"]["c005_after"]=batch.verify_c005()
                p.idle(c)
                p.clean_repo(p.LOCAL,ACCEPTED)
                local.load_install(ACCEPTED)
                report["checks"]["accepted_state"]=True
            except Exception:
                report["checks"]["postflight"]=False
        if not all(report["checks"].values()):
            report["status"]="candidate_failed"
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="candidate_review_required" else 1

if __name__=="__main__":
    sys.exit(main())

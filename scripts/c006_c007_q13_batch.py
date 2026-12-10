#!/usr/bin/env python3
"""Read-only public Q13 benchmark and optional visual candidate trial.
No production checkout/config/service update. One existing C005 guard.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys
import c006_c007_q_batch as batch
from tethys_quality.quick_bench import compare

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--public-visual",action="store_true")
    args=parser.parse_args()
    report={"checkpoint":"C008Q13","revision":args.revision,"status":"candidate_failed","checks":{},"probes":{}}
    c=None
    before=cid=tcp=None
    stage="preflight"
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        # Keep candidate source readable to the existing isolated worker.
        from c006_c007_q_promote import source_access
        batch.require(os.geteuid()==0 and batch.ROOT==batch.CANDIDATE,"candidate_checkout_required")
        batch.require(batch.operator.git(batch.ROOT,"rev-parse","HEAD")==args.revision,"revision_mismatch")
        source_access(batch.ROOT)
        c=batch.trusted_candidate(args.revision)
        batch.require(batch.operator.git(Path("/opt/tethys-search-evidence"),"rev-parse","HEAD")==
                      "b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193","accepted_q10_required")
        before,cid,tcp=c.base.fingerprint(),c.base.inspect_core(),batch.listeners()
        report["checks"]["c005_before"]=True
        stage="lookup"
        report["probes"]["lookup"]=compare(batch.baseline_request)
        if args.public_visual:
            stage="iqdb"
            with c.lock():
                batch.operator.preflight()
                iqdb=batch.operator.visual_search({"operation":"visual_search","profile":"standard","consent":True,
                      "providers":["iqdb"],"mode":"visual_similarity","fixture":"trace_public","max_results":5})
            # Only counts and enums; no result links, user content or raw traces.
            report["probes"]["iqdb"]={"status":iqdb.get("status"),"error":iqdb.get("error"),
                "matches":len(iqdb.get("matches",[])),
                "providers":[{k:p[k] for k in ("provider","status","error","http_status") if k in p} for p in iqdb.get("providers",[])]}
            stage="lens"
            lens=batch.lens_probe(c)
            report["probes"]["lens"]=lens
        report["status"]="candidate_review_required"
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=stage,error_type=type(exc).__name__)
    finally:
        if c is not None:
            try:
                checks=report["checks"]
                checks["c005_after"]=batch.verify_c005()
                checks["standard_unchanged"]=before is not None and c.base.fingerprint()==before and c.base.inspect_core()==cid
                checks["tcp_listeners_unchanged"]=tcp is not None and batch.listeners()==tcp
                checks["no_guard_retained"]=not c.guard_exists()
                if not all(checks.values()):
                    report["status"]="candidate_failed"
            except Exception:
                report["status"]="candidate_failed"
                report["checks"]["postflight"]=False
    print(json.dumps(report,ensure_ascii=False,sort_keys=True),flush=True)
    return 0 if report["status"]=="candidate_review_required" else 1

if __name__=="__main__":
    sys.exit(main())

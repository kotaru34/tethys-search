#!/usr/bin/env python3
"""Next optional Search VM candidate: extended categories + markup + Lens.
No promotion or production runtime changes. Fixed public queries only.
"""
import argparse
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import c006_c007_q_batch as batch
from tethys_quality.extended import settings,memberships,probe,EXTENDED,CASES
from tethys_quality.browser_audit import html_audit

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--revision",required=True)
    p.add_argument("--public-lens",action="store_true")
    args=p.parse_args()
    report={"checkpoint":"C008Q11","revision":args.revision,"status":"candidate_failed","checks":{},"probes":{}}
    c=None
    before=cid=tcp=None
    stage="preflight"
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        c=batch.trusted_candidate(args.revision)
        batch.require(batch.operator.git(Path("/opt/tethys-search-evidence"),"rev-parse","HEAD")=="b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193","accepted_q10_required")
        before,cid,tcp=c.base.fingerprint(),c.base.inspect_core(),batch.listeners()
        report["checks"]["c005_before"]=True
        stage="trial"
        with tempfile.TemporaryDirectory(prefix="tethys-q11-",dir="/run") as tmp:
            Path(tmp).chmod(0o755)
            trial=batch.Trial(c,tmp,settings)
            try:
                trial.start()
                report["checks"]["same_standard_exit"]=c.c4rt.container_exit(cid)==c.c4rt.container_exit(trial.name)
                batch.require(report["checks"]["same_standard_exit"],"trial_exit_mismatch")
                status,mime,raw=trial.request("/config",timeout=10)
                batch.require(status==200 and mime=="application/json","trial_config")
                m=memberships(json.loads(raw))
                report["probes"]["membership"]=m
                report["checks"]["extended_category_parity"]=m["parity"]
                batch.require(m["parity"],"extended_category_parity")
                stage="quality"
                report["probes"]["quality"]=probe(trial.request,set(m["loaded"]))
                stage="browser_markup"
                reports={}
                # Current and candidate HTML are retrieved without loading
                # their subresources. This is not a browser network capture.
                for cat,q,lang in (("images","Nalgene wide mouth water bottle","en"),("videos","FRRouting BGP tutorial","en")):
                    for label,request in (("current",batch.baseline_request),("candidate",trial.request)):
                        try:
                            code,mime,body=request("/search",{"q":q,"categories":cat,"language":lang,"format":"html"},timeout=25)
                            reports[label+"_"+cat]=html_audit(body,"http://127.0.0.1:8080/") if code==200 and mime=="text/html" else {"status":"unavailable"}
                        except (OSError,ValueError,RuntimeError):
                            reports[label+"_"+cat]={"status":"unavailable"}
                report["probes"]["browser_markup"]=reports
            except (Exception,KeyboardInterrupt):
                report["probes"]["trial_diagnostics"]=trial.diagnostics()
                raise
            finally:
                report["checks"]["trial_removed"]=trial.stop()
        stage="lens"
        if args.public_lens:
            report["probes"]["lens"]=batch.lens_probe(c)
            report["checks"]["lens_negative_checks"]=report["probes"]["lens"]["negative_checks"]
        else:
            report["probes"]["lens"]={"status":"not_requested"}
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

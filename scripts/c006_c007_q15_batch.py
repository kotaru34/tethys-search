#!/usr/bin/env python3
"""Read-only, bounded post-Q14R acceptance. No production config changes.
Each part is independently resumable. Public fixtures only.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import signal
import sys
import tempfile
import traceback
import c006_c007_q_batch as batch
import c006_c007_q_promote as promote
from tethys_quality.extended import settings,memberships
from tethys_quality.extended_trial import category_probe,cache_probe,visual_summary
from tethys_quality.browser_audit import html_audit

ACCEPTED="e49af62e8df9dff008a1dcbd87f0a6749d2d5418"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--part",choices=("cache","visual","extended"),required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008Q15","revision":args.revision,"part":args.part,
            "status":"candidate_failed","checks":{},"probes":{}}
    c=None
    before=cid=tcp=None
    stage="preflight"
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        batch.require(batch.ROOT==batch.CANDIDATE and os.geteuid()==0,"candidate_checkout_required")
        promote.clean_repo(batch.ROOT,args.revision)
        promote.source_access(batch.ROOT)
        c=batch.trusted_candidate(args.revision)
        promote.clean_repo(promote.LOCAL,ACCEPTED)
        promote.clean_repo(promote.REMOTE,promote.REMOTE_REV)
        batch.require(not os.path.lexists(promote.FAULT) and not c.guard_exists(),"operator_review_required")
        before,cid,tcp=c.base.fingerprint(),c.base.inspect_core(),batch.listeners()
        checks=report["checks"]
        probes=report["probes"]
        checks["c005_before"]=True
        stage=args.part
        if args.part=="cache":
            import c006_c007_gateway_install as local
            local.load_install(ACCEPTED)
            user="q15_"+secrets.token_hex(8)
            probes["cache"]=cache_probe(lambda row,chat:local.client(local.MODEL,"execute",row,user,chat))
        elif args.part=="visual":
            with c.lock():
                batch.operator.preflight()
                iqdb=batch.operator.visual_search({"operation":"visual_search","profile":"standard","consent":True,
                      "providers":["iqdb"],"mode":"visual_similarity","fixture":"iqdb_demo_public","max_results":5})
            probes["iqdb"]=visual_summary(iqdb)
            # One independent Lens fixture and normal consent flow; no
            # retry or second upload if the provider refuses.
            lens=batch.lens_probe(c)
            probes["lens"]=visual_summary(lens)
            checks["lens_negative_checks"]=lens["negative_checks"]
        else:
            with tempfile.TemporaryDirectory(prefix="tethys-q15-",dir="/run") as tmp:
                Path(tmp).chmod(0o755)
                trial=batch.Trial(c,tmp,settings)
                try:
                    trial.start()
                    checks["same_standard_exit"]=c.c4rt.container_exit(cid)==c.c4rt.container_exit(trial.name)
                    batch.require(checks["same_standard_exit"],"trial_exit_mismatch")
                    status,mime,raw=trial.request("/config",timeout=10)
                    batch.require(status==200 and mime=="application/json","trial_config")
                    m=memberships(json.loads(raw))
                    checks["extended_category_parity"]=m["parity"]
                    batch.require(m["parity"],"extended_category_parity")
                    probes["category_membership"]=m["pools"]
                    probes["quality"]=category_probe(trial.request,set(m["loaded"]))
                    audits={}
                    for cat,q in (("images","Nalgene wide mouth water bottle"),("videos","FRRouting BGP tutorial")):
                        try:
                            code,mime,body=trial.request("/search",{"q":q,"categories":cat,"language":"en","format":"html"},timeout=25)
                            audits[cat]=html_audit(body,"http://127.0.0.1:8080/") if code==200 and mime=="text/html" else {"status":"unavailable"}
                        except (OSError,ValueError,RuntimeError):
                            audits[cat]={"status":"unavailable"}
                    probes["browser_markup"]=audits
                except (Exception,KeyboardInterrupt):
                    probes["trial_diagnostics"]=trial.diagnostics()
                    raise
                finally:
                    checks["trial_removed"]=trial.stop()
        report["status"]="candidate_review_required"
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=stage,error_type=type(exc).__name__)
        report["frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-3:]]
    finally:
        if c is not None:
            try:
                checks=report["checks"]
                checks["c005_after"]=batch.verify_c005()
                checks["standard_unchanged"]=before is not None and c.base.fingerprint()==before and c.base.inspect_core()==cid
                checks["tcp_listeners_unchanged"]=tcp is not None and batch.listeners()==tcp
                checks["no_guard_retained"]=not c.guard_exists()
                checks["no_backend_fault"]=not os.path.lexists(promote.FAULT)
                checks["evidence_unchanged"]=batch.operator.git(promote.LOCAL,"rev-parse","HEAD")==ACCEPTED
                if not all(checks.values()):
                    report["status"]="candidate_failed"
            except Exception:
                report["status"]="candidate_failed"
                report["checks"]["postflight"]=False
    print(json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="candidate_review_required" else 1

if __name__=="__main__":
    sys.exit(main())

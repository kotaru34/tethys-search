#!/usr/bin/env python3
"""Read-only same-response C006/C007 quality comparison on the accepted product.
No installed checkout switch, settings edit, image upload or provider retry.
"""
import argparse
import json
import os
import re
import sys
import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
import c006_c007_q_batch as batch
import c006_c007_gateway_install as local
import c006_c007_remote_install as remote
from tethys_quality.quick_trial import compare

OLD="95de01254adf65e8285c2ae6495fe3278d3c7dc3"
CASES=(
    ("exact_entity","FreeBSD","wiki","en",("en.wikipedia.org","wikidata.org")),
    ("german","Berlin","wiki","de",("de.wikipedia.org","wikidata.org")),
    ("ukrainian","Київ","wiki","uk",("uk.wikipedia.org","wikidata.org")),
    ("documentation","FRRouting BGP configuration","tech","en",("docs.frrouting.org",)),
    ("ambiguous","Mercury","standard","en",()),
)

def evaluate(probes):
    observed=[r for r in probes.values() if r.get("status") in ("ok","partial") and r.get("candidate_evidence")]
    ranked=[r for r in observed if r.get("expected_rank_candidate")]
    return {
        "reference_targets":len(ranked)>=2,
        "no_observed_target_regression":all(not r.get("expected_rank_baseline") or
            r.get("expected_rank_candidate") is not None and r["expected_rank_candidate"]<=r["expected_rank_baseline"]
            for r in probes.values() if r.get("expected_target")),
        "no_numeric_regression":all(not r.get("baseline_disagreement") or r.get("candidate_disagreement") for r in probes.values()),
        "mercury_ambiguity_observed":probes.get("ambiguous",{}).get("baseline_status")=="ambiguous",
        "mercury_ambiguity_preserved":probes.get("ambiguous",{}).get("baseline_status")=="ambiguous" and
            probes.get("ambiguous",{}).get("candidate_status")=="ambiguous",
        "bounded_observed_latency":bool(observed) and all(r.get("elapsed_ms",999999)<=5000 for r in observed),
    }

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C006C007QualityTrial","revision":args.revision,"status":"failed","production_revision":OLD,"checks":{}}
    try:
        os.umask(0o077)
        m.revisions(args.revision)
        c=batch.trusted_candidate(args.revision)
        p.clean_repo(p.LOCAL,OLD)
        p.clean_repo(p.REMOTE,OLD)
        local.load_install(OLD)
        p.idle(c)
        before=m.invariants(c)
        firewall=remote.firewall_snapshot()
        old_source=m.git(batch.ROOT,"show",OLD+":src/tethys_quality/quick.py")
        scope={"__name__":"tethys_quality.product_baseline","__package__":"tethys_quality"}
        exec(compile(old_source,"product_baseline.py","exec"),scope)
        report["probes"]=compare(batch.baseline_request,scope["summarize"],cases=CASES,budget=4000)
        p.idle(c)
        p.clean_repo(p.LOCAL,OLD)
        p.clean_repo(p.REMOTE,OLD)
        local.load_install(OLD)
        m.verified_c005(m.NEW_C005)
        report["checks"]=evaluate(report["probes"])|{"unchanged_runtime":m.invariants(c)==before,
                                                     "unchanged_firewall":remote.firewall_snapshot()==firewall,
                                                     "c005_verified":True}
        report["status"]="observed" if all(report["checks"].values()) else "partial_observation"
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,ensure_ascii=True,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="observed" else 1

if __name__=="__main__":
    sys.exit(main())

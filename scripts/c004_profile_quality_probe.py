#!/usr/bin/env python3
"""Read-only comparison of current Bing Web quality on fixed public queries."""
import argparse
import fcntl
import json
import os
import re
import stat
import sys
import time
import c006_c007_product_migrate as product
import c004_profile_migrate as prior
from c006_c007_product_migrate import p,m,batch,local,remote
from tethys_quality.profile_search import root_request,seal_matches
from tethys_quality.measure import normalize
from tethys_quality.profile_relevance import screen
from tethys_quality.rank import rank

PRODUCTION="1239113d1042d6a98189c2af3e079bf1203aa882"
CASES=(("en","Debian installation storage documentation","auto","debian.org"),
       ("de","Bundesnetzagentur Breitbandmessung Festnetz","de-DE","bundesnetzagentur.de"))
ALLOWED={"CHECKPOINT.md","README.md","docs/c004-profile-quality.md","docs/c004-profile-migration.md",
         "src/tethys_quality/profile_search.py","src/tethys_quality/profile_relevance.py",
         "src/tethys_evidence/gateway_dispatch.py","tests/evidence/test_profile_relevance.py",
         "tests/evidence/test_profile_search_candidate.py","docs/product-release-gate.md",
         "scripts/c004_profile_quality_probe.py"}
def probe(c,role,q,lang,target):
    # Isolate the documented Bing quality symptom. DDG was refused in
    # the operator chat and is deliberately excluded from this probe.
    from urllib.parse import urlsplit
    start=time.monotonic()
    fields={"q":q,"format":"json","language":lang,"engines":"bing","safesearch":"1"}
    code,mime,raw=root_request(c,role,fields,diagnostic=True)
    p.require(code==200 and mime=="application/json","profile_probe_response")
    rows,meta=normalize(json.loads(raw),{"bing"})
    filtered,quality=screen(rows,q)
    def target_rank(items):
        for i,r in enumerate(items[:10],1):
            host=urlsplit(r["url"]).hostname or ""
            if host==target or host.endswith("."+target):
                return i
        return None
    return {"provider_status":meta["status"],"engines_returned":meta["engines_returned"],
            "engine_failures":meta["engine_failures"],"candidate_count":len(rows),
            "weak_bing_rows":quality["weak_bing_rows"],
            "before_target_rank":target_rank(rank(rows,q,10)),
            "after_target_rank":target_rank(rank(filtered,q,10)),
            "remaining_candidates":len(filtered),"elapsed_ms":round((time.monotonic()-start)*1000)}
def run(revision,report):
    m.revisions(revision)
    p.require(set(m.git(batch.ROOT,"diff","--name-only",PRODUCTION,revision).splitlines())<=ALLOWED,"quality_probe_scope")
    c=batch.trusted_candidate(revision)
    values,old_c003,_,before=prior.accepted(c)
    inv,_,after=prior.load(prior.directory(PRODUCTION),PRODUCTION,before)
    prior.q.check_install(c,PRODUCTION,values,old_c003,after,inv)
    admission=json.loads(after["local_config"])["profile_search"]
    with c.lock():
        p.idle(c)
        p.require(seal_matches(c,admission),"profile_runtime_unverified")
        # At most two public test queries, both on Tor. If an engine
        # reports refusal/suspension, stop rather than issue another probe.
        for label,q,lang,target in CASES:
            result=probe(c,"tor",q,lang,target)
            report["probes"][label]=result
            p.require(seal_matches(c,admission),"profile_runtime_unverified")
            if any(x["reason"] in ("access_denied","rate_limited","challenge","suspended_unknown")
                   for x in result["engine_failures"]):
                report["stopped_on_provider_refusal"]=True
                break
    prior.q.check_install(c,PRODUCTION,values,old_c003,after,inv)
    report["status"]="profile_quality_observed"
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C004ProfileQuality","revision":args.revision,"status":"failed","probes":{}}
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        fd=os.open(product.LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(args.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="profile_quality_observed" else 1
if __name__=="__main__":
    sys.exit(main())

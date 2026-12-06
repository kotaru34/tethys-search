#!/usr/bin/env python3
"""Explicit public-fixture visual search; separate from accepted C005 smoke.
No account, paid call, retries, or private input. Reports actual provider outcomes.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import time
from urllib.parse import urlsplit

ROOT=Path("/opt/tethys-search-evidence")
CLI=ROOT/"scripts/c006_c007.py"
C005=Path("/opt/tethys-search/scripts/c005.py")
# Olgierd, CC BY 2.0, outdoors photograph (2019), not a catalog rendering.
# https://commons.wikimedia.org/wiki/File:Nalgene_Wide_Mouth_water_bottle_(49126638208).jpg
# https://creativecommons.org/licenses/by/2.0/
FIXTURE="nalgene_public"

def invoke(row,timeout=240):
    start=time.monotonic()
    try:
        p=sp.run([sys.executable,"-B",str(CLI)],input=json.dumps(row).encode(),
                 stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
        r=json.loads(p.stdout)
        if not isinstance(r,dict):
            raise ValueError()
    except (OSError,ValueError,sp.TimeoutExpired):
        r={"status":"unavailable","error":"operator_runtime"}
    return r,round((time.monotonic()-start)*1000)

def verify_c005():
    p=sp.run([sys.executable,"-B",str(C005),"verify"],capture_output=True,timeout=40)
    try:
        return p.returncode==0 and json.loads(p.stdout).get("status")=="local_fetch_ready_external_gates_pending"
    except ValueError:
        return False

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--public-photo",action="store_true",required=True,
                        help="consent to sending the CC BY public bottle photo, cropped and reencoded, to selected providers")
    parser.add_argument("--provider",action="append",choices=("yandex_cbir","bing_visual"),
                        help="target one or both providers; default both")
    args=parser.parse_args()
    providers=list(dict.fromkeys(args.provider or ["yandex_cbir","bing_visual"]))
    if os.geteuid()!=0 or Path(__file__).resolve()!=ROOT/"scripts/c006_c007_visual_smoke.py":
        print('{"status":"unavailable","error":"operator_checkout_required"}')
        return 1
    rev=sp.check_output(["git","-C",str(ROOT),"rev-parse","HEAD"],text=True).strip()
    report={"checkpoint":"C006-visual","revision":rev,"status":"candidate_visual_pending",
            "checks":{"c005_before":verify_c005()},"probes":{}}
    if not report["checks"]["c005_before"]:
        print(json.dumps(report,sort_keys=True));return 1
    base={"operation":"visual_search","profile":"standard","providers":providers,
          "mode":"product","fixture":FIXTURE,"crop":[240,405,480,955],"max_results":10}
    try:
        # Negative cases are rejected before network or parser operations.
        for key,row in (
            ("consent_denied",base|{"consent":False}),
            ("private_denied",base|{"consent":True,"profile":"private"}),
            ("unknown_provider_denied",base|{"consent":True,"providers":["unknown"]})):
            r,ms=invoke(row,40)
            expected="visual_limits" if key=="unknown_provider_denied" else "explicit_standard_provider_consent_required"
            report["checks"][key]=r.get("error")==expected
            report["probes"][key]={"status":r.get("status"),"error":r.get("error"),"elapsed_ms":ms}
        # No text hint: results must originate from the image, not its known label.
        r,ms=invoke(base|{"consent":True})
        matches=r.get("matches",[])
        if not isinstance(matches,list):
            matches=[]
        # This is candidate evidence, not proof of correct product identity.
        sample=[{k:x[k] for k in ("source_url","title","match_type","evidence","identity_verified") if k in x}
                for x in matches[:10] if isinstance(x,dict)]
        sources=[{k:x[k] for k in ("source_url","title","match_type","provider","provider_rank","identity_verified") if k in x}
                 for x in r.get("source_evidence",[])[:10] if isinstance(x,dict)]
        hints=[{k:x[k] for k in ("title","match_type","provider","provider_rank","identity_verified") if k in x}
               for x in r.get("image_hints",[])[:10] if isinstance(x,dict)]
        names=[str(x.get("title","")).casefold() for x in sample]
        report["checks"]["visual_candidates"]=r.get("status") in ("ok","partial") and bool(sample)
        report["checks"]["direct_product_candidates"]=any(x.get("match_type")=="product" for x in sample)
        report["checks"]["correlated_visual_candidates"]=any(
            e.get("link_basis") in ("image_url_exact","title_exact","image_url_and_title_exact")
            for x in sample for e in x.get("evidence",[]) if isinstance(e,dict))
        report["checks"]["direct_visual_page_candidates"]=any(
            x.get("match_type")=="visual_similarity" and any(e.get("match_type")=="visual_similarity" and "link_basis" not in e
                for e in x.get("evidence",[]) if isinstance(e,dict)) for x in sample)
        report["checks"]["source_evidence"]=bool(sources)
        report["checks"]["unlinked_visual_hints"]=bool(hints)
        report["checks"]["known_brand_title_signal"]=any("nalgene" in x for x in names)
        report["checks"]["known_brand_source_signal"]=any("nalgene" in str(x.get("title","")).casefold() for x in sources)
        report["checks"]["known_brand_hint_signal"]=any("nalgene" in str(x.get("title","")).casefold() for x in hints)
        all_rows=sample+sources+hints
        report["checks"]["identity_not_overclaimed"]=bool(all_rows) and all(x.get("identity_verified") is False for x in all_rows)
        report["probes"]["public_bottle"]={"status":r.get("status"),"error":r.get("error"),
                "providers":r.get("providers",[]),"acquisition":r.get("acquisition",[]),
                "stage":r.get("stage"),"matches":sample,"source_evidence":sources,"image_hints":hints,"elapsed_ms":ms}
    finally:
        report["checks"]["c005_after"]=verify_c005()
    required=("c005_before","c005_after","consent_denied","private_denied","unknown_provider_denied")
    if all(report["checks"].get(k) is True for k in required):
        if report["checks"].get("visual_candidates"):
            report["status"]="candidate_visual_results_manual_review_required"
        elif report["checks"].get("source_evidence") or report["checks"].get("unlinked_visual_hints"):
            report["status"]="candidate_visual_partial_evidence_product_gate_pending"
        elif report["probes"]["public_bottle"].get("error")=="visual_fixture_unavailable":
            report["status"]="candidate_visual_fixture_unavailable"
        elif report["probes"]["public_bottle"].get("stage")=="image_normalization":
            report["status"]="candidate_visual_preprocessing_failed"
        else:
            report["status"]="candidate_visual_provider_unavailable"
    else:
        report["status"]="candidate_visual_smoke_failed"
    report["not_verified"]=["independent_result_page_corroboration","custom_decorated_object","new_unindexed_photo",
                            "provider_reliability","private_tor_payload_admission","production_gateway"]
    print(json.dumps(report,ensure_ascii=True,sort_keys=True),flush=True)
    return 0 if all(report["checks"].get(k) is True for k in required) else 1

if __name__=="__main__":
    sys.exit(main())

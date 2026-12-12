"""Bounded same-profile document enrichment for an already admitted search."""
import time
from tethys_evidence.lookup import lookup,canonical
from tethys_search.fetch_policy import FetchError
from .measure import public_reference

def document_lookup(raw,profile,category,query,limit,budget,fetch_top,fetch_document,start):
    rows=raw.get("results",[])
    sources=[]
    provenance={}
    targets=[]
    failures=[]
    for row in rows[:12]:
        if row.get("profile")!=profile:
            return {"status":"unavailable","profile":profile,"error":"backend_profile_mismatch"}
        try:
            key=canonical(row["url"],profile)
        except (ValueError,TypeError,FetchError):
            failures.append("source_url_invalid")
            continue
        if key in provenance:
            continue
        provenance[key]=row["engines"]
        targets.append(row)
        if row.get("snippet"):
            sources.append({"profile":profile,"url":key,"title":row["title"][:500],
                            "kind":"snippet","text":row["snippet"]})
    attempted=fetched=0
    for row in targets[:fetch_top]:
        # Allow enough time for a complete second C005 transaction within
        # the existing 330s outer deadline, including worker cleanup.
        if attempted and time.monotonic()-start>=90:
            failures.append("lookup_time_budget")
            break
        attempted+=1
        doc=fetch_document(profile,row["url"])
        if not isinstance(doc,dict) or doc.get("profile")!=profile:
            return {"status":"unavailable","profile":profile,"error":"backend_profile_mismatch"}
        if doc.get("error")=="profile_runtime_unverified":
            return {"status":"blocked","profile":profile,"error":"profile_runtime_unverified"}
        final=public_reference(doc.get("url"))
        text=doc.get("markdown")
        if (doc.get("status") not in ("ok","partial") or not final or not isinstance(text,str)
            or not text.strip() or doc.get("error") in ("access_interstitial","no_extracted_text")
            or "access_interstitial" in (doc.get("warnings") or [])):
            failures.append("document_unavailable")
            continue
        try:
            key=canonical(final,profile)
        except (ValueError,TypeError,FetchError):
            failures.append("document_url_invalid")
            continue
        # Provenance describes the discovered URL, including its validated
        # redirect destination. Never attribute a different profile.
        provenance[key]=sorted(set(provenance.get(key,[]))|set(row["engines"]))
        sources.append({"profile":profile,"url":key,"title":str(doc.get("title") or row["title"])[:500],
                        "kind":"document","text":text[:16000]})
        fetched+=1
    result=lookup(query,sources,profile=profile,max_chars=budget)
    for item in result["evidence"]:
        item.update(profile=profile,engines=provenance[item["url"]])
    result["evidence"]=result["evidence"][:limit]
    result["evidence_chars"]=sum(len(x["excerpt"]) for x in result["evidence"])
    if not result["evidence"] and raw["status"] in ("unavailable","blocked","rate_limited","unsupported","invalid_request"):
        result["status"]=raw["status"]
    elif result["status"]=="ok" and (raw["status"]=="partial" or fetched<fetch_top):
        result["status"]="partial"
    return result|{"category":category,"language":raw.get("language","auto"),"lookup_mode":"document_enriched",
        "lookup_ms":round((time.monotonic()-start)*1000),"fetched_documents":fetched,"fetch_attempted":attempted,
        "fetch_requested":fetch_top,"fetch_errors":sorted(set(failures)),"search_status":raw["status"],
        "engines_returned":raw.get("engines_returned",[]),"engine_failures":raw.get("engine_failures",[]),
        "blocked_engines":raw.get("blocked_engines",[]),"search_errors":raw.get("errors",[]),
        "weak_bing_rows":raw.get("weak_bing_rows",0)}

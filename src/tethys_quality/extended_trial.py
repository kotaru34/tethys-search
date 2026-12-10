"""Compact fixed-fixture acceptance: no raw result titles, URLs or content."""
import time
from .extended import EXTENDED,CASES,PROBE_CASE
from .measure import assess

FIELDS=("status","error","elapsed_ms","results","errors","blocked_engines",
        "engines_returned","native_target_rank","ranked_target_rank","unique_hosts_top5",
        "foreign_rows","requested_engines")

def summary(row):
    return {k:row[k] for k in FIELDS if k in row}

def category_probe(request,loaded,*,assess_fn=assess,sleep=time.sleep):
    blocked=set()
    out={"categories":{},"optional":{}}
    def one(case,engines):
        allowed=tuple(x for x in engines if x in loaded and x not in blocked)
        result=assess_fn(request,case,allowed,candidate=False)
        blocked.update(x for x in result.get("blocked_engines",[]) if x in allowed)
        sleep(.5)
        return summary(result)|{"target_expected":bool(case[4])}
    for cat,pool in EXTENDED.items():
        out["categories"][cat]={case[0]:one(case,pool) for case in CASES[cat]}
    # Optional package providers are relevant to the Python/PHP gap;
    # neither is enabled by this trial. Do not retry refusals.
    for name in ("pypi","packagist"):
        out["optional"][name]=one(PROBE_CASE[name],(name,))
    out["blocked"]=sorted(blocked)
    return out

def cache_probe(model):
    row={"operation":"fetch","profile":"standard",
         "url":"https://raw.githubusercontent.com/searxng/searxng/8db8dcca1d56edcc537a5094384b6d32fa264ae4/searx/settings.yml",
         "mode":"documentation","max_chars":1000}
    keys=("status","error","snapshot_chars","snapshot_truncated","cache_ttl_seconds",
          "next_offset","continuation_unavailable","offset","cache_hit")
    first=model(row,"cache_fixture")
    result={"first":{k:first[k] for k in keys if k in first},"cache_observed":False}
    if not first.get("next_offset"):
        return result
    second=model(row|{"offset":first["next_offset"]},"cache_fixture")
    result["second"]={k:second[k] for k in keys if k in second}
    def same(second):
        return (second.get("status")=="ok" and second.get("cache_hit") is True
                and second.get("retrieved_at")==first.get("retrieved_at")
                and second.get("budget")==first.get("budget"))
    result["cache_observed"]=same(second) and second.get("offset")==first["next_offset"]
    if result["cache_observed"] and first.get("snapshot_chars",0)>50000:
        later=model(row|{"offset":49000},"cache_fixture")
        result["late_window"]={k:later[k] for k in keys if k in later}
        result["past_old_limit"]=same(later) and later.get("offset")==49000 and bool(later.get("markdown"))
    isolated=model(row|{"offset":first["next_offset"]},"other_fixture")
    result["cross_chat_isolated"]=isolated.get("error")=="snapshot_expired" and not isolated.get("cache_hit")
    return result

def visual_summary(row):
    # Provider similarity is not independent identity. Do not output result
    # URLs, titles, user data or uploaded-image URLs in the relay.
    matches=row.get("matches",[])
    scores=[]
    for item in matches[:20]:
        for ev in item.get("evidence",[])[:4]:
            score=ev.get("provider_similarity_percent")
            if type(score) in (int,float) and 0<=score<=100:
                scores.append(score)
    providers=[]
    for p in row.get("providers",[])[:2]:
        fields=("provider","status","error","http_status","direct_product_count","similar_count","source_count","linked_visual_count")
        safe={k:p[k] for k in fields if k in p}
        # Existing transport has already sanitized traces. Retain only
        # fixed route/status labels and consent/page diagnostic counts.
        safe["http_trace"]=[{k:e[k] for k in ("method","http_status","redirect_origin","redirect_path","consent_schema","page_schema","lens_schema") if k in e}
                           for e in p.get("http_trace",[])[:8]]
        providers.append(safe)
    return {"status":row.get("status"),"error":row.get("error"),
            "matches":len(matches),"source_evidence":len(row.get("source_evidence",[])),
            "image_hints":len(row.get("image_hints",[])),
            "provider_similarity_percent":{"count":len(scores),"max":max(scores,default=None),
                 "above_90":sum(s>=90 for s in scores)},"identity_verified":False,
            "providers":providers}

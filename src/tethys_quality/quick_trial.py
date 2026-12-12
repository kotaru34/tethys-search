"""Compare exact old and new rankers on the same public provider response.
No private queries, raw results, URLs or response text in receipts.
"""
import json
import time
from urllib.parse import urlsplit
from .quick import FAST_POOLS,summarize,ENGINE_TIMEOUT,HTTP_TIMEOUT
from .policy import fields
from .measure import normalize
from tethys_evidence.lookup_ingest import structured_rows

CASES=(
    ("character","Kirby Nintendo character appearance","standard","en",("nintendo.com","kirby.nintendo.com","wikirby.com")),
    ("software","Python programming language","standard","en",("python.org","en.wikipedia.org")),
    ("documentation","FRRouting BGP configuration","tech","en",("docs.frrouting.org",)),
    ("ambiguous","Mercury","standard","en",()),
)

def target_rank(result,domains):
    for i,r in enumerate(result.get("evidence",[]),1):
        h=urlsplit(r["url"]).hostname or ""
        if any(h==x or h.endswith("."+x) for x in domains):
            return i
    return None

def compare(request,baseline,sleep=time.sleep,cases=CASES,*,budget=1100):
    if type(budget) is not int or not 300<=budget<=6000:
        raise ValueError("invalid_budget")
    blocked=set()
    report={}
    for label,q,category,lang,targets in cases:
        pool=tuple(e for e in FAST_POOLS[category] if e not in blocked)
        if not pool:
            report[label]={"status":"not_requested_after_provider_refusal","expected_target":bool(targets)}
            continue
        start=time.monotonic()
        try:
            params=fields(q,category,lang)
            code,mime,raw=request("/search",dict(params,engines=",".join(pool),timeout_limit=str(ENGINE_TIMEOUT)),timeout=HTTP_TIMEOUT)
            if code!=200 or mime!="application/json":
                if code in (401,403,429):
                    blocked.update(pool)
                report[label]={"status":"unavailable","http_status":code,"expected_target":bool(targets)}
                continue
            payload=json.loads(raw)
            rows,meta=normalize(payload,set(pool),category)
            blocked.update(meta["blocked_engines"])
            if category in ("standard","wiki"):
                rows.extend({"title":b["title"],"url":b["url"],"snippet":b["text"][:800],"kind":"structured"}
                    for b in structured_rows(payload,category,q))
            old=baseline(rows,q,5,budget)
            new=summarize(rows,q,5,budget)
            report[label]={"status":meta["status"],"elapsed_ms":round((time.monotonic()-start)*1000),
                "expected_target":bool(targets),"expected_rank_baseline":target_rank(old,targets),
                "expected_rank_candidate":target_rank(new,targets),"baseline_evidence":len(old["evidence"]),
                "candidate_evidence":len(new["evidence"]),"candidate_status":new["status"],
                "baseline_status":old["status"],"baseline_disagreement":bool(old.get("possible_numeric_disagreement")),
                "candidate_effective_status":"unavailable" if not new["evidence"] and meta["status"]=="unavailable" else "partial" if new["status"]=="ok" and meta["status"]=="partial" else new["status"],
                "candidate_competing_contexts":new.get("competing_contexts"),"candidate_evidence_url_count":new.get("evidence_url_count"),
                "candidate_disagreement":bool(new.get("possible_numeric_disagreement")),
                "weak_sources_omitted":new.get("weak_sources_omitted",0),
                "source_roles":[x["source_role"] for x in new["evidence"]],
                "baseline_chars":len(json.dumps(old,ensure_ascii=False,separators=(",",":"))),
                "candidate_chars":len(json.dumps(new,ensure_ascii=False,separators=(",",":"))),
                "engines_returned":meta["engines_returned"],"blocked_engines":meta["blocked_engines"]}
        except (OSError,ValueError,TypeError,KeyError,RuntimeError):
            report[label]={"status":"unavailable","expected_target":bool(targets)}
        sleep(.5)
    return report

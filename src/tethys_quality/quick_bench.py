"""Fixed public comparison; no user input, raw URLs, excerpts or query logs.
Use the same approved SearXNG loopback transport in both variants.
"""
import json
import time
from urllib.parse import urlsplit
from .policy import fields,POOLS
from .measure import normalize
from .rank import rank
from .api import execute
from tethys_evidence.lookup import lookup
from tethys_evidence.lookup_ingest import structured_rows

CASES=(
    ("network_docs","FRRouting BGP configuration","tech","en",("docs.frrouting.org",)),
    ("entity","FreeBSD operating system","standard","en",("freebsd.org","en.wikipedia.org")),
    ("disambiguated","Mercury planet","standard","en",("science.nasa.gov","en.wikipedia.org")),
    ("ambiguous","Mercury","standard","en",()),
)

def baseline(request,args):
    q,cat=args["query"],args["category"]
    status,mime,raw=request("/search",fields(q,cat,args["language"]),timeout=25)
    if status!=200 or mime!="application/json":
        return {"status":"unavailable"}
    payload=json.loads(raw)
    rows,meta=normalize(payload,set(POOLS[cat]),cat)
    sources=[{"profile":"standard","url":r["url"],"title":r["title"],"kind":"snippet","text":r["snippet"]}
             for r in rank(rows,q,5,category=cat) if r["snippet"]]
    boxes=structured_rows(payload,cat,q)
    result=lookup(q,sources+boxes,max_chars=2400)
    return result|{"search_status":meta["status"],"structured_provenance":"searxng_entity_reference_not_independent_fetch"}

def compare(request):
    report={}
    for i,(label,q,category,lang,targets) in enumerate(CASES):
        args={"operation":"quick_lookup","query":q,"category":category,"language":lang,"fetch_top":0,"max_results":5}
        observed={}
        blocked=False
        for variant in (("fast","baseline") if i%2 else ("baseline","fast")):
            if blocked:
                observed[variant]={"status":"not_requested_after_provider_refusal"}
                continue
            health={"engines_returned":[],"blocked_engines":[],"errors":[]}
            def wrapped(path,params,**kwargs):
                nonlocal blocked
                response=request(path,params,**kwargs)
                try:
                    code,mime,raw=response
                    if code in (401,403,429):
                        blocked=True
                    if code==200 and mime=="application/json":
                        payload=json.loads(raw)
                        _,meta=normalize(payload,set(params["engines"].split(",")),category)
                        health.update({k:meta[k] for k in health})
                        blocked=blocked or bool(meta.get("blocked_engines"))
                except (ValueError,KeyError,TypeError):
                    pass
                return response
            start=time.monotonic()
            try:
                result=execute(wrapped,args) if variant=="fast" else baseline(wrapped,args)
                evidence=result.get("evidence",[])
                def target_match(r):
                    host=urlsplit(r.get("url","")).hostname or ""
                    return any(host==t or host.endswith("."+t) for t in targets)
                observed[variant]={"status":result.get("status"),"search_status":result.get("search_status"),
                    "elapsed_ms":round((time.monotonic()-start)*1000),
                    "json_chars":len(json.dumps(result,ensure_ascii=False,separators=(",",":"))),
                    "evidence_count":len(evidence),
                    "target_rank":next((n for n,r in enumerate(evidence,1) if target_match(r)),None),
                    "provider_refusal":blocked,**health}
            except (OSError,ValueError,RuntimeError,KeyError,TypeError):
                observed[variant]={"status":"unavailable","elapsed_ms":round((time.monotonic()-start)*1000),
                                   "provider_refusal":blocked,**health}
            time.sleep(.5)
        report[label]=observed
    return report

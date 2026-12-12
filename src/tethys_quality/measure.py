"""Fixed-public-query evaluation shared by guest smoke and unit tests."""
from urllib.parse import urlsplit
import json
import time
from .policy import POOLS,fields,repo_name,MARKETS
from .rank import rank,compact_rows,exact_repository
from .provider_health import failures,classify_reason
from tethys_evidence.visual_normalize import clean_text
from tethys_search.fetch_policy import target,FetchError
from tethys_remote.quality import url_key
import subprocess

# These are navigation targets, not a complete set of relevant documents.
# Path criteria prevent counting unrelated pages of a known vendor as hits.
CASES=(
    ("frr","FRRouting BGP configuration documentation","tech","en",("docs.frrouting.org",),("bgp",)),
    ("pve","Proxmox VE ZFS storage documentation","standard","en",("pve.proxmox.com",),("zfs","storage")),
    ("git_exact","searxng/searxng","git","en",("github.com",),()),
    ("german","Bundesnetzagentur Breitbandmessung Nachweisverfahren Festnetz","standard","de",("bundesnetzagentur.de","breitbandmessung.de"),()),
    ("ukrainian","Львівобленерго передати показники лічильника","standard","uk",("loe.lviv.ua",),()),
    ("hardware","NVIDIA Tesla V100 PCIe 32 GB datasheet","standard","en",("nvidia.com",),("v100","tesla")),
    ("wiki","FreeBSD","wiki","en",("wikipedia.org",),("freebsd",)),
    ("image","Nalgene wide mouth water bottle","image","en",(),()),
    ("video","FRRouting BGP tutorial","video","en",(),()),
)
BASELINE={
    "standard":("duckduckgo","bing","wikipedia","wikidata"),
    "wiki":("wikipedia","wikidata"),"git":("github",),
    "tech":("github","stackoverflow","arch linux wiki"),
    "image":("bing images",),"video":("youtube","bing videos"),
}
# Avoid retesting previously blocked Brave/DDG media without a new hypothesis.
BLOCK_MARKERS=("captcha","too many requests","rate limit","429","403","access denied","blocked","suspended")

def public_reference(raw,*,onion_only=False):
    try:
        if isinstance(raw,str) and raw.startswith("//"):
            raw="https:"+raw
        t=target(raw,"tor" if onion_only else "standard")
        return t.url if not t.literal and t.onion==onion_only else None
    except (ValueError,TypeError,FetchError):
        return None

def normalize(payload,allowed,category="standard",market=None,*,onion_only=False):
    if onion_only and (category!="onion" or set(allowed)!={"ahmia"}):
        raise ValueError("onion_category_scope")
    if not isinstance(payload,dict) or not isinstance(payload.get("results"),list):
        raise ValueError("search_schema")
    seen=set()
    rows=[]
    foreign=0
    for hit in payload["results"][:100]:
        if not isinstance(hit,dict):
            continue
        names=hit.get("engines",[])
        names={x for x in names[:32] if isinstance(x,str)} if isinstance(names,list) else set()
        if isinstance(hit.get("engine"),str):
            names.add(hit["engine"])
        if not names or not names<=allowed:
            foreign+=1
            continue
        url=public_reference(hit.get("url"),onion_only=onion_only)
        image=public_reference(hit.get("img_src")) if category=="image" else None
        key=(url_key(url),url_key(image)) if image else url_key(url)
        title=clean_text(hit.get("title"),300)
        if not url or not title or key in seen:
            continue
        if market:
            domain=MARKETS[market]
            host=urlsplit(url).hostname or ""
            if host!=domain and not host.endswith("."+domain):
                continue
        seen.add(key)
        row={"url":url,"title":title,"snippet":clean_text(hit.get("content"),800),
             "engines":sorted(names),"profile":"standard"}
        if image:
            row["image_url"]=image
        if category=="video":
            from .video import metadata
            row.update(metadata(hit))
        if market:
            row.update(market=market,identity_verified=False,availability_verified=False)
        rows.append(row)
    errors=payload.get("unresponsive_engines")
    malformed_errors=not isinstance(errors,list)
    errors=errors[:40] if isinstance(errors,list) else []
    blocked=set()
    kinds={"unknown"} if malformed_errors else set()
    for e in errors:
        if not isinstance(e,(list,tuple)) or len(e)<2 or not isinstance(e[0],str) or not isinstance(e[1],str):
            kinds.add("unknown")
            continue
        detail=e[1].casefold()
        reason,_=classify_reason(detail)
        if reason in ("rate_limited","challenge","access_denied","suspended_unknown") or any(s in detail for s in BLOCK_MARKERS):
            if e[0] in allowed:
                blocked.add(e[0])
            kinds.add("blocked_or_rate_limited")
        elif "timeout" in detail:
            kinds.add("timeout")
        else:
            kinds.add("provider_error")
    status=("partial" if kinds or foreign else "ok") if rows else ("unavailable" if kinds or foreign else "no_results")
    return rows,{"status":status,"errors":sorted(kinds),"blocked_engines":sorted(blocked),
                 "engine_failures":failures(errors,allowed),
                 "foreign_rows":foreign,"results":len(rows),
                 "engines_returned":sorted({e for x in rows for e in x["engines"]})}

def target_rank(rows,case):
    _,query,category,_,domains,paths=case
    for i,row in enumerate(rows[:10],1):
        p=urlsplit(row["url"])
        if category=="git":
            if exact_repository(row["url"],repo_name(query)):
                return i
            continue
        if any(p.hostname==d or (p.hostname or "").endswith("."+d) for d in domains) and (
            not paths or any(term in p.path.casefold() for term in paths)):
            return i
    return None

def assess(request,case,engines,*,candidate=True,market=None):
    label,q,category,lang,_,_=case
    if not engines:
        return {"status":"unavailable","error":"no_eligible_engines","requested_engines":[]}
    params=fields(q,category,lang,market) if candidate else {"q":q,"format":"json","language":lang,"safesearch":"1"}
    params["engines"]=",".join(engines)
    start=time.monotonic()
    report={"requested_engines":list(engines),"language":lang}
    try:
        code,mime,raw=request("/search",params,timeout=25)
        if code!=200 or mime!="application/json":
            raise ValueError("search_response")
        rows,meta=normalize(json.loads(raw),set(engines),category,market)
        original=rows[:20]
        ranked=rank(original,q,10,category=category)
        compact=compact_rows(original,q,5,category=category,max_chars=7000)
        def preview(items):
            return [{"title":x["title"],"host":urlsplit(x["url"]).hostname,"engines":x["engines"]} for x in items[:5]]
        report.update(meta,native_target_rank=target_rank(original,case),
                      ranked_target_rank=target_rank(ranked,case),
                      native_top5=preview(original),ranked_top5=preview(ranked),
                      unique_hosts_top5=len({urlsplit(x["url"]).hostname for x in ranked[:5]}),
                      native_chars=len(json.dumps(original[:5],ensure_ascii=False,separators=(",",":"))),
                      compact_chars=len(json.dumps(compact,ensure_ascii=False,separators=(",",":"))))
    except (OSError,ValueError,TypeError,KeyError,RecursionError,RuntimeError,subprocess.TimeoutExpired):
        report.update(status="unavailable",error="search_request_failed",results=0)
    report["elapsed_ms"]=round((time.monotonic()-start)*1000)
    return report

def query_batch(baseline,trial,loaded):
    out={"baseline":{},"candidate":{},"providers":{}}
    blocked=set()
    base_blocked=set()
    # One explicit probe per candidate, independent of default preferences.
    # Do not retry CAPTCHA or other refusal. Only Google/CSE are new to this
    # run; independent media and Fynd are optional candidate experiments.
    probe_case=CASES[0]
    for engine in ("google cse","google cse images","fynd","mwmbl","seznam","yahoo"):
        if engine not in loaded:
            out["providers"][engine]={"status":"not_loaded"}
            continue
        case=CASES[-2] if engine=="google cse images" else probe_case
        r=assess(trial,case,(engine,))
        out["providers"][engine]=r
        blocked.update(r.get("blocked_engines",[]))
        time.sleep(0.5)
    eligible=[e for e in ("fynd",) if e not in blocked and out["providers"].get(e,{}).get("native_target_rank") is not None][:1]
    out["experimental_addition"]=eligible
    for case in CASES:
        label,q,cat,lang,_,_=case
        r=assess(baseline,case,tuple(e for e in BASELINE[cat] if e not in base_blocked),candidate=False)
        out["baseline"][label]=r
        base_blocked.update(r.get("blocked_engines",[]))
        r=assess(trial,case,tuple(e for e in POOLS[cat] if e in loaded and e not in blocked))
        out["candidate"][label]=r
        blocked.update(r.get("blocked_engines",[]))
        if eligible and cat in ("standard","tech") and label in ("frr","german","ukrainian"):
            trial_pool=tuple(e for e in (*POOLS[cat],*eligible) if e in loaded and e not in blocked)
            if any(e in trial_pool for e in eligible):
                x=assess(trial,case,trial_pool)
                out.setdefault("with_experiment",{})[label]=x
                blocked.update(x.get("blocked_engines",[]))
        time.sleep(0.5)
    # Explicit regional merchant references, never claims of stock/identity.
    market_case=("market_bottle","Nalgene Tritan wide mouth 32 oz water bottle","standard","de",(),())
    out["market"]={}
    for market in ("amazon_de","ebay_de","aliexpress"):
        r=assess(trial,market_case,tuple(e for e in POOLS["standard"] if e in loaded and e not in blocked and e not in ("wikipedia","wikidata")),market=market)
        out["market"][market]=r
        blocked.update(r.get("blocked_engines",[]))
    out["blocked_baseline"]=sorted(base_blocked)
    out["blocked_candidate"]=sorted(blocked)
    return out

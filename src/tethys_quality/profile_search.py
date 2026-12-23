"""Profile-bound search and lookup over the C004 worker transport."""
import http.client
import hashlib
import re
from pathlib import Path
import json
import os
import urllib.parse
import time
from .policy import language,query_text,repo_name
from .measure import normalize
from .rank import compact_rows
from .profile_relevance import screen
from .profile_engines import EXTRA_POOLS, EXTRA_ENGINES, IMAGE_POOL, configured_engines
from tethys_remote.profile_catalog import profile_category_allowed

PROFILES=("private","tor")
POOLS={
    "standard":("duckduckgo","bing","wikipedia"),
    "wiki":("wikipedia","wikidata"),
    "git":("github",),
    "tech":("github","duckduckgo"),
    "science":("arxiv",),
    "news":("bing news",),
    "community":("hackernews",),
    "image":IMAGE_POOL,
    "onion":("ahmia",),
}|EXTRA_POOLS
VIDEO_SCOPES={"all":POOLS["video"],"youtube":("youtube",),"federated":("sepiasearch",)}

class ProviderNotConfigured(ValueError):
    pass
MAX_REPLY=4*1024*1024
FIELDS={"operation","profile","query","category","language","max_results","max_chars","video_scope","engine"}
# Optional explicit family engine selection within the installed profile pool.
# Google CSE and Yandex text are not installed on these isolated workers.
ENGINE_CHOICES={"standard":("bing","duckduckgo","brave","wikipedia"),
                "image":("bing images","wikicommons.images"),
                "video":("bing videos","youtube","sepiasearch"),
                "news":("bing news",)}

def error(profile,status,code):
    return {"profile":profile,"status":status,"error":code}

def compile_search(row):
    if not isinstance(row,dict) or not set(row)<=FIELDS or row.get("operation")!="search":
        raise ValueError("profile_search_arguments")
    profile=row.get("profile")
    category=row.get("category","standard")
    if profile not in PROFILES or not profile_category_allowed(profile,"search",category):
        raise ValueError("profile_search_scope")
    scope=row.get("video_scope","all")
    if scope not in VIDEO_SCOPES or ("video_scope" in row and category!="video"):
        raise ValueError("invalid_video_scope")
    q=query_text(row.get("query"))
    limit=row.get("max_results",10)
    budget=row.get("max_chars",12000)
    if type(limit) is not int or not 1<=limit<=20 or type(budget) is not int or not 1000<=budget<=48000:
        raise ValueError("profile_search_arguments")
    lang=language(row.get("language","auto"))
    query="repo:"+repo_name(q) if category=="git" and repo_name(q) else q
    pool=VIDEO_SCOPES[scope] if category=="video" else POOLS[category]
    if "engine" in row:
        engine=row["engine"]
        if not isinstance(engine,str) or engine not in ENGINE_CHOICES.get(category,()) or "video_scope" in row:
            raise ValueError("profile_engine_unavailable")
        pool=(engine,)
    params={"q":query,"format":"json","language":lang,"engines":",".join(pool),"safesearch":"1"}
    return profile,category,q,limit,budget,params

def execute(row,request,*,admitted=()):
    profile=row.get("profile") if isinstance(row,dict) else None
    if profile not in PROFILES or profile not in admitted:
        return error(profile if profile in PROFILES else None,"blocked","profile_not_admitted")
    try:
        profile,category,q,limit,budget,params=compile_search(row)
    except (ValueError,TypeError):
        return error(profile,"unsupported","profile_search_scope")
    try:
        # Exactly one call, to the explicitly selected profile. The transport
        # must independently bind that profile and never consult Standard.
        code,mime,raw=request(profile,params)
        if code!=200 or mime!="application/json" or type(raw) is not bytes or not 1<=len(raw)<=MAX_REPLY:
            raise ValueError("profile_response")
        rows,meta=normalize(json.loads(raw),set(params["engines"].split(",")),category,onion_only=category=="onion")
        # Set provenance on normalized rows, not on arbitrary backend fields.
        rows=[dict(x,profile=profile) for x in rows]
        candidate_count=len(rows)
        rows,quality=screen(rows,q)
        if category=="image":
            rows=[r for r in rows if r.get("image_url")]
        if category=="video":
            from .video import youtube,within_site,requested_site,relevance
            scope=row.get("video_scope","all")
            site=requested_site(q)
            if scope=="youtube":
                rows=[r for r in rows if youtube(r["url"])]
            if site:
                rows=[r for r in rows if within_site(r["url"],site)]
            strong=[r for r in rows if relevance(r,q)>=0.5]
            quality.update(video_scope=scope,weak_video_rows=len(rows)-len(strong))
            rows=sorted(strong or [r for r in rows if relevance(r,q)>0],key=lambda r:relevance(r,q),reverse=True)
        results=compact_rows(rows,q,limit,category=category,max_chars=budget)
        status=("insufficient" if candidate_count and not results else "partial" if quality["weak_bing_rows"] else meta["status"])
        return meta|quality|{"profile":profile,"status":status,"category":category,"language":params["language"],
                     "results":results,"ranking":"shared_q10","candidate_count":candidate_count,"returned_count":len(results)}
    except ProviderNotConfigured:
        return error(profile,"unavailable","profile_provider_not_configured")
    except (OSError,ValueError,RuntimeError,TypeError,KeyError,AttributeError,RecursionError,http.client.HTTPException):
        return error(profile,"unavailable","profile_search_failed")

def compile_lookup(row):
    if not isinstance(row,dict) or row.get("operation")!="quick_lookup" or not set(row)<=FIELDS|{"fetch_top","refresh"}:
        raise ValueError("profile_lookup_arguments")
    if not profile_category_allowed(row.get("profile"),"quick_lookup",row.get("category","standard")) or "video_scope" in row:
        raise ValueError("profile_lookup_scope")
    if type(row.get("fetch_top",0)) is not int or not 0<=row.get("fetch_top",0)<=2:
        raise ValueError("profile_lookup_fetch_unavailable")
    if "refresh" in row and type(row["refresh"]) is not bool:
        raise ValueError("profile_lookup_arguments")
    budget=row.get("max_chars",1100 if row.get("fetch_top",0)==0 else 2400)
    if type(budget) is not int or not 300<=budget<=6000:
        raise ValueError("profile_lookup_arguments")
    search={k:v for k,v in row.items() if k not in ("fetch_top","refresh","max_chars")}
    search.update(operation="search",max_chars=48000,max_results=20)
    profile,category,q,_,_,_=compile_search(search)
    limit=row.get("max_results",10)
    if type(limit) is not int or not 1<=limit<=20:
        raise ValueError("profile_lookup_arguments")
    return profile,category,q,limit,budget,search

def execute_lookup(row,request,*,admitted=(),fetch_document=None):
    profile=row.get("profile") if isinstance(row,dict) else None
    if profile not in PROFILES or profile not in admitted:
        return error(profile if profile in PROFILES else None,"blocked","profile_not_admitted")
    try:
        profile,category,q,limit,budget,search=compile_lookup(row)
    except (ValueError,TypeError):
        return error(profile,"unsupported","profile_lookup_scope")
    fetch_top=row.get("fetch_top",0)
    if fetch_top and fetch_document is None:
        return error(profile,"unsupported","profile_lookup_fetch_unavailable")
    if fetch_top:
        from tethys_evidence.lookup import tokens
        if not tokens(q):
            return error(profile,"invalid_request","empty_query_terms")
    from .quick import summarize
    start=time.monotonic()
    raw=execute(search,request,admitted=admitted)
    rows=raw.get("results",[])
    if fetch_top:
        from .profile_document_lookup import document_lookup
        return document_lookup(raw,profile,category,q,limit,budget,fetch_top,fetch_document,start)
    result=summarize(rows,q,limit,budget)
    if not result["evidence"] and raw["status"] in ("unavailable","blocked","rate_limited","unsupported","invalid_request"):
        result["status"]=raw["status"]
    elif result["status"]=="ok" and raw["status"]=="partial":
        result["status"]="partial"
    by_url={x["url"]:x for x in rows}
    for item in result["evidence"]:
        source=by_url[item["url"]]
        item.update(profile=profile,engines=source["engines"])
    result.update(profile=profile,category=category,language=raw.get("language","auto"),
                  lookup_mode="fast_preview",lookup_ms=round((time.monotonic()-start)*1000),
                  search_status=raw["status"],engines_returned=raw.get("engines_returned",[]),
                  blocked_engines=raw.get("blocked_engines",[]),search_errors=raw.get("errors",[]),
                  engine_failures=raw.get("engine_failures",[]),weak_bing_rows=raw.get("weak_bing_rows",0),
                  fetched_documents=0)
    if not result["evidence"]:
        if result["weak_bing_rows"] and raw["status"]=="insufficient":
            result["error"]="low_relevance"
        elif raw.get("error"):
            result["error"]=raw["error"]
        result["next_step"]="No relevant attributed preview available. Stop if providers are unavailable; use broader search only with a materially different query."
    return result

def runtime_binding(c,profile):
    # Accepted C005 routine validates ownership, namespaces and process
    # network namespace identities before either endpoint is contacted.
    v,cid,fingerprint=c.c004_state()
    rt=c.c4rt
    name=rt.NAMES[profile]
    ident=rt.docker_id(name)
    if not ident:
        raise ValueError("profile_worker_missing")
    st=json.loads(rt.out("docker","inspect","--format","{{json .State}}",ident))
    if st.get("Running") is not True or type(st.get("Pid")) is not int or st["Pid"]<=1 or not st.get("StartedAt"):
        raise ValueError("profile_worker_not_running")
    return v,cid,fingerprint,ident,st["Pid"],st["StartedAt"]

def root_request(c,profile,params,*,connection=http.client.HTTPConnection,diagnostic=False):
    """Call the installed root-only veth listener by its fixed IPv4 address.

    Caller must hold the existing C005 lock and have verified the reviewed
    runtime pins. Direct HTTP, no proxy, redirects, provider cookie, arbitrary
    endpoint, or user query in subprocess command lines. HTTP timeout is an
    inactivity bound; the existing outer operator deadline remains necessary.
    """
    if os.geteuid()!=0 or profile not in PROFILES:
        raise ValueError("profile_transport_denied")
    if not isinstance(params,dict) or set(params)!={"q","format","language","engines","safesearch"}:
        raise ValueError("profile_transport_fields")
    allowed={",".join(x) for x in (*POOLS.values(),*VIDEO_SCOPES.values())}
    allowed.update(e for pool in ENGINE_CHOICES.values() for e in pool)
    # Trusted local diagnostic only; not a model argument or extra provider.
    if diagnostic is True:
        allowed={"bing"}
    if params["format"]!="json" or params["safesearch"]!="1" or params["engines"] not in allowed:
        raise ValueError("profile_transport_fields")
    requested=set(params["engines"].split(","))
    if "ahmia" in requested and profile!="tor":
        raise ValueError("onion_requires_tor")
    # The expanded pools require the reviewed settings migration. Existing
    # pools remain compatible with the original sealed C004 inventory.
    if requested.intersection(EXTRA_ENGINES) or params["engines"] in ENGINE_CHOICES["standard"]:
        path=c.c4rt.STATE/profile/"settings/settings.yml"
        with path.open("rb") as stream:
            data=stream.read(65537)
        if len(data)>65536 or not requested<=set(configured_engines(data.decode("utf-8"))):
            raise ProviderNotConfigured("profile_provider_not_configured")
    before=runtime_binding(c,profile)
    endpoint=c.c4cfg.HOST[profile][2]
    body=urllib.parse.urlencode(params).encode("ascii")
    if len(body)>8192:
        raise ValueError("profile_request_budget")
    conn=connection(endpoint,8080,timeout=25)
    try:
        conn.request("POST","/search",body=body,headers={"Content-Type":"application/x-www-form-urlencoded",
                     "Accept":"application/json","Connection":"close"})
        response=conn.getresponse()
        mime=response.getheader("Content-Type","").split(";",1)[0].strip().lower()
        # Never follow a redirect or decode an unexpected response type.
        raw=response.read(MAX_REPLY+1) if response.status==200 and mime=="application/json" else b""
        if len(raw)>MAX_REPLY:
            raise ValueError("profile_response_budget")
        result=response.status,mime,raw
    finally:
        conn.close()
    if runtime_binding(c,profile)!=before:
        raise ValueError("profile_runtime_changed")
    return result

def validate_admission(value):
    if not isinstance(value,dict) or set(value) not in ({"profiles","runtime_sha256"},{"profiles","runtime_sha256","fetch_profiles"},{"profiles","runtime_sha256","fetch_profiles","visual_profiles"}):
        raise ValueError("profile_search_config")
    profiles=value["profiles"]
    if not isinstance(profiles,list) or not profiles or any(x not in PROFILES for x in profiles) or len(set(profiles))!=len(profiles):
        raise ValueError("profile_search_config")
    fetch=value.get("fetch_profiles",[])
    if not isinstance(fetch,list) or any(x not in profiles for x in fetch) or len(set(fetch))!=len(fetch):
        raise ValueError("profile_search_config")
    visual=value.get("visual_profiles",[])
    if not isinstance(visual,list) or any(x not in fetch for x in visual) or len(set(visual))!=len(visual):
        raise ValueError("profile_search_config")
    if not isinstance(value["runtime_sha256"],str) or not re.fullmatch(r"[a-f0-9]{64}",value["runtime_sha256"]):
        raise ValueError("profile_search_config")
    return value

def runtime_seal(c):
    # Local-only digest. Bind the audited configuration, current boot,
    # namespace identities, worker process lifetime, scoped nft rules,
    # routes and addresses. A restart/drift needs renewed local review.
    from .profile_review import inventory
    v,cid,fp=c.c004_state()
    rt,cfg=c.c4rt,c.c4cfg
    checks,digest=inventory(c,v)
    if not all(checks.values()):
        raise ValueError("profile_runtime_unverified")
    names={role:Path("/run/netns",name).stat().st_ino for role,name in cfg.NS.items()}
    workers={}
    for role in PROFILES:
        _,_,_,ident,pid,started=runtime_binding(c,role)
        workers[role]=(ident,pid,started)
    addresses={}
    routes={}
    for role,ns in cfg.NS.items():
        addresses[role]=json.loads(rt.out("ip","-n",ns,"-j","-4","addr","show"))
        routes[role]=json.loads(rt.out("ip","-n",ns,"-j","-4","route","show","table","all"))
    # Addresses may contain transient lifetimes; exclude countdown values,
    # retaining the actual address/prefix and device identity.
    for links in addresses.values():
        for link in links:
            for address in link.get("addr_info",[]):
                address.pop("valid_life_time",None)
                address.pop("preferred_life_time",None)
    for entries in routes.values():
        for route in entries:
            route.pop("expires",None)
    actual=[f"{x['local']}/{x['prefixlen']}" for link in addresses["uplink"]
            if link.get("ifname")==v["nic"] for x in link.get("addr_info",[]) if x.get("family")=="inet"]
    if actual!=[v["address"]]:
        raise ValueError("profile_runtime_unverified")
    settings={}
    for role in PROFILES:
        path=rt.STATE/role/"settings/settings.yml"
        st=path.lstat()
        import stat
        if not stat.S_ISREG(st.st_mode) or st.st_mode&0o022 or not 1<=st.st_size<=65536:
            raise ValueError("profile_runtime_unverified")
        settings[role]=hashlib.sha256(path.read_bytes()).hexdigest()
    local={"configuration":v,"workers":workers,"namespaces":names,"nft":digest,"settings":settings,
           "addresses":addresses,"routes":routes,"boot":Path("/proc/sys/kernel/random/boot_id").read_text().strip()}
    return hashlib.sha256(json.dumps(local,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def seal_matches(c,admission):
    try:
        return runtime_seal(c)==validate_admission(admission)["runtime_sha256"]
    except Exception:
        return False

"""Video metadata and bounded provider research, not a media downloader."""
from urllib.parse import urlsplit
import re
from tethys_evidence.visual_normalize import clean_text
from tethys_remote.quality import terms

def metadata(hit):
    out={"result_kind":"indexed_video","playback_verified":False}
    for key in ("author","length","duration","publishedDate"):
        val=hit.get(key)
        if isinstance(val,str) and val.strip():
            out[key]=clean_text(val,160)
        elif type(val) is int and 0<=val<=31536000:
            out[key]=val
    return out

def youtube(url):
    host=(urlsplit(url).hostname or "").casefold()
    return host=="youtu.be" or host=="youtube.com" or host.endswith(".youtube.com")

def relevance(row,query):
    q=terms(" ".join(t for t in query.split() if not t.startswith("site:")))
    return len(q&terms(row.get("title","")))/max(1,len(q))

CASES=(
    ("technical","FRRouting BGP tutorial","en"),
    ("community","site:reddit.com cat knocking over glass video","en"),
    ("news","site:dw.com video renewable energy Germany","de"),
    ("federated","PeerTube introduction video","en"),
)
FIRST=("google videos","qwant videos","bing videos","dailymotion","vimeo",
       "sepiasearch","wikicommons.videos","mediathekviewweb")

def probe(request,loaded):
    from .measure import assess
    from .policy import POOLS
    import time
    results={}
    for engine in FIRST:
        if engine not in loaded:
            results[engine]={"status":"not_loaded"}
            continue
        label,q,lang=CASES[2] if engine=="mediathekviewweb" else CASES[3] if engine in ("sepiasearch","wikicommons.videos") else CASES[0]
        case=(label,q,"video",lang,(),())
        r=assess(request,case,(engine,))
        results[engine]=r
        time.sleep(0.5)
    broad=("google videos","qwant videos","bing videos")
    platform=("dailymotion","vimeo","sepiasearch","wikicommons.videos")
    def viable(e):
        r=results.get(e,{})
        return r.get("status")=="ok" and any(
            relevance(x,CASES[3][1] if e in ("sepiasearch","wikicommons.videos") else CASES[0][1])>=0.5
            for x in r.get("native_top5",[])
        )
    selected=[e for e in broad if viable(e)][:1]+[e for e in platform if viable(e)][:2]
    composites={}
    blocked=set()
    for label,q,lang in CASES:
        case=(label,q,"video",lang,(),())
        pool=tuple(e for e in (*POOLS["video"],*selected) if e in loaded and e not in blocked)
        r=assess(request,case,pool)
        blocked.update(r.get("blocked_engines",[]))
        r["non_youtube_top5"]=sum(not youtube("https://"+x["host"]) for x in r.get("native_top5",[]))
        r["topical_non_youtube_top5"]=sum(not youtube("https://"+x["host"]) and relevance(x,q)>=0.5 for x in r.get("native_top5",[]))
        composites[label]=r
    return {"providers":results,"comparison_pool":selected,"composites":composites,
            "ddg_videos":"not_retried_after_previous_refusal","promotion":"manual_quality_review"}


def requested_site(query):
    # One unambiguous positive site selector. No arbitrary host fetches.
    sites=re.findall(r"(?:^|\s)site:([a-z0-9.-]+)(?=\s|$)",query.casefold())
    if len(sites)!=1 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,63}",sites[0]):
        return None
    return sites[0]

def within_site(url,site):
    host=(urlsplit(url).hostname or "").casefold()
    return host==site or host.endswith("."+site)

def needs_page_discovery(rows,query):
    site=requested_site(query)
    if site:
        return not any(within_site(x["url"],site) and relevance(x,query)>=0.25 for x in rows[:10])
    return sum(relevance(x,query)>=0.5 for x in rows[:10])<3

def page_references(request,query,lang,limit=5):
    """At most one ordinary web search, using the same Standard transport.
    Results are page references, not verified clips or stream URLs.
    """
    import json
    from .measure import normalize
    from .rank import compact_rows
    from .policy import fields
    engines=("google cse","duckduckgo")
    params=fields(query+" video" if "video" not in terms(query) and len(query)<=494 else query,"standard",lang)
    params["engines"]=",".join(engines)
    try:
        code,mime,raw=request("/search",params,timeout=12)
        if code!=200 or mime!="application/json":
            return []
        rows,_=normalize(json.loads(raw),set(engines),"standard")
        site=requested_site(query)
        rows=[r for r in rows if (not site or within_site(r["url"],site)) and relevance(r,query)>=0.25]
        refs=compact_rows(rows,query,limit,category="standard",max_chars=4000)
        return [r|{"result_kind":"video_page_reference","playback_verified":False} for r in refs]
    except (OSError,ValueError,TypeError,RuntimeError,KeyError):
        return []

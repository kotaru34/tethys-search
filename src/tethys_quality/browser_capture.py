"""Aggregate local HAR evidence without emitting request data or making traffic."""
from collections import Counter
from urllib.parse import urlsplit,urljoin

MAX_HAR=32*1024*1024
MAX_ENTRIES=5000
RESOURCE_TYPES=frozenset(("document","stylesheet","image","media","font","script","texttrack","xhr","fetch","eventsource","websocket","manifest","ping","preflight","other"))
PROXY_PATHS=frozenset(("/image","/image_proxy","/favicon_proxy"))

def origin(value):
    if not isinstance(value,str) or len(value)>16384:
        raise ValueError("invalid_origin")
    p=urlsplit(value)
    if p.scheme not in ("http","https") or not p.hostname or p.username is not None or p.password is not None:
        raise ValueError("invalid_origin")
    return (p.scheme,p.hostname.lower(),p.port or (443 if p.scheme=="https" else 80))

def classify_url(value,base):
    if not isinstance(value,str) or not 1<=len(value)<=16384:
        return "invalid"
    try:
        p=urlsplit(value)
        if p.scheme in ("data","blob"):
            return "inline"
        if p.scheme in ("http","https"):
            return "same_origin" if origin(value)==base else "external"
        if p.scheme in ("ws","wss"):
            return "websocket"
        return "other"
    except (ValueError,TypeError,UnicodeError):
        return "invalid"

def audit_har(payload,expected_origin):
    if not isinstance(expected_origin,str) or len(expected_origin)>2048:
        raise ValueError("invalid_origin")
    base=origin(expected_origin)
    p=urlsplit(expected_origin)
    if p.path not in ("","/") or p.query or p.fragment:
        raise ValueError("origin_only")
    if not isinstance(payload,dict) or not isinstance(payload.get("log"),dict):
        raise ValueError("har_schema")
    entries=payload["log"].get("entries")
    if not isinstance(entries,list):
        raise ValueError("har_schema")
    counts=Counter()
    by_type={}
    proxies=Counter()
    redirects=Counter()
    statuses=Counter()
    cached=0
    missing_resource_type=0
    for entry in entries[:MAX_ENTRIES]:
        if not isinstance(entry,dict) or not isinstance(entry.get("request"),dict) or not isinstance(entry.get("response"),dict):
            counts["invalid"]+=1
            continue
        req=entry["request"]
        res=entry["response"]
        url=req.get("url")
        kind=classify_url(url,base)
        counts[kind]+=1
        resource=entry.get("_resourceType")
        if not isinstance(resource,str) or resource not in RESOURCE_TYPES:
            resource="unknown"
            missing_resource_type+=1
        by_type.setdefault(resource,Counter())[kind]+=1
        status=res.get("status")
        if type(status) is not int or not 0<=status<=599:
            status_class="unknown"
        elif status==0:
            status_class="no_http_response"
        elif status>=400:
            status_class="http_error"
        elif status>=300:
            status_class="redirect_or_not_modified"
        elif status>=200:
            status_class="success"
        else:
            status_class="other"
        statuses[status_class]+=1
        if entry.get("_fromCache") is True or entry.get("_fromDiskCache") is True or entry.get("_fromMemoryCache") is True or entry.get("_fromServiceWorker") is True:
            cached+=1
        if kind=="same_origin" and urlsplit(url).path in PROXY_PATHS:
            proxies[status_class]+=1
        redirect=res.get("redirectURL")
        if isinstance(redirect,str) and redirect and len(redirect)<=16384 and kind in ("same_origin","external"):
            try:
                redirects[classify_url(urljoin(url,redirect),base)]+=1
            except (ValueError,UnicodeError):
                redirects["invalid"]+=1
    truncated=len(entries)>MAX_ENTRIES
    return {"scope":"har_entries_only_not_packet_capture_or_complete_browser_history",
            "entries_total":len(entries),"entries_examined":min(len(entries),MAX_ENTRIES),
            "input_truncated":truncated,"counts":dict(sorted(counts.items())),
            "by_resource_type":{k:dict(sorted(v.items())) for k,v in sorted(by_type.items())},
            "http_status_classes":dict(sorted(statuses.items())),
            "native_proxy_statuses":dict(sorted(proxies.items())),
            "redirect_target_classes":dict(sorted(redirects.items())),
            "explicit_cache_or_service_worker_entries":cached,
            "missing_resource_type":missing_resource_type,
            "external_http_entries_observed":counts["external"],
            "external_or_non_http_entries_observed":sum(counts[k] for k in ("external","websocket","other","invalid")),
            "same_origin_entries_observed":counts["same_origin"],
            "complete_within_entry_budget":not truncated and counts["invalid"]==0}

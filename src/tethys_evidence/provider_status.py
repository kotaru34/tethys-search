"""Classify provider outcomes without logging arbitrary provider error text."""
from tethys_search.fetch_policy import FetchError,target

def error_class(value):
    if not isinstance(value,str):
        return "unknown"
    s=value.casefold()
    if "timeout" in s or "timed out" in s:
        return "timeout"
    if "captcha" in s or "challenge" in s:
        return "challenge"
    if "429" in s or "too many requests" in s or "rate limit" in s:
        return "rate_limited"
    if "403" in s or "401" in s or "forbidden" in s or "access denied" in s:
        return "blocked"
    if "suspended" in s:
        return "suspended"
    if "network" in s or "connect" in s or "dns" in s:
        return "network_error"
    if "parse" in s or "json" in s or "decode" in s:
        return "parse_error"
    if "disabled" in s or "unknown engine" in s:
        return "engine_unavailable"
    return "unknown"

def searx_reverse_status(payload,engine="tineye"):
    if engine!="tineye" or not isinstance(payload,dict) or not isinstance(payload.get("results"),list):
        raise ValueError("search_schema")
    seen=set()
    for hit in payload["results"][:100]:
        if not isinstance(hit,dict):
            continue
        if hit.get("engine")!=engine and not (isinstance(hit.get("engines"),list) and engine in hit["engines"]):
            continue
        try:
            seen.add(target(hit.get("url"),"standard").url)
        except (FetchError,ValueError,TypeError):
            pass
    errors=payload.get("unresponsive_engines")
    reasons=set()
    if isinstance(errors,list):
        for entry in errors[:100]:
            if isinstance(entry,(tuple,list)) and len(entry)>=2 and entry[0]==engine:
                reasons.add(error_class(entry[1]))
            elif isinstance(entry,dict) and entry.get("engine")==engine:
                reasons.add(error_class(entry.get("error")))
            elif entry==engine:
                reasons.add("unknown")
    if seen:
        status="partial" if reasons else "ok"
    elif reasons:
        status="unavailable"
    else:
        # Empty result does not prove that the configured engine ran.
        status="insufficient"
    return {"status":status,"provider":"tineye_searxng","attributed_matches":len(seen),
            "unresponsive_engines":len(errors) if isinstance(errors,list) else None,
            "provider_error_classes":sorted(reasons)}

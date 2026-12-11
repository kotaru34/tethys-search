"""Sanitized SearXNG failure classification; never retries or sends provider traffic."""
import re

CSE_ENGINES=("google cse","google cse images")
PINNED_DEFAULT_SUSPEND_SECONDS=180
PINNED_DEFAULT_METRICS=True

def classify_reason(message):
    if not isinstance(message,str):
        return "unknown",False
    text=message[:2048].strip().casefold()
    suspended="suspended:" in text
    if "toomanyrequests" in text or "too many request" in text or "rate limit" in text or re.search(r"\b429\b",text):
        return "rate_limited",suspended
    if "captcha" in text or "challenge" in text:
        return "challenge",suspended
    if "accessdenied" in text or "access denied" in text or "forbidden" in text or re.search(r"\b(?:402|403)\b",text):
        return "access_denied",suspended
    if "timeout" in text or "timed out" in text:
        return "timeout",suspended
    if suspended:
        return "suspended_unknown",True
    if "jsondecode" in text or "xpath" in text or "keyerror" in text:
        return "parser_error",False
    return "provider_error",False

def failures(errors,allowed):
    result={}
    if not isinstance(errors,list):
        return []
    for row in errors[:40]:
        if not isinstance(row,(list,tuple)) or len(row)<2 or not isinstance(row[0],str) or row[0] not in allowed:
            continue
        reason,suspended=classify_reason(row[1])
        key=(row[0],reason,suspended)
        result[key]={"engine":row[0],"reason":reason,"suspended":suspended}
    return [result[k] for k in sorted(result)]

def cse_context(row):
    """Distinguish pinned adapter phases, never return raw provider parameters."""
    if not isinstance(row,dict):
        return None
    file=row.get("filename")
    fn=row.get("function")
    if not isinstance(file,str) or not isinstance(fn,str):
        return None
    parts=file.replace("\\","/").split("/")
    cse=parts[-3:]==["searx","engines","google_cse.py"]
    params=row.get("log_parameters")
    messages=[x[:2048] for x in params[:8] if isinstance(x,str)] if isinstance(params,(list,tuple)) else []
    cls=row.get("exception_classname")
    cls=cls[:256] if isinstance(cls,str) else ""
    log=row.get("log_message")
    reason,_=classify_reason(" ".join([cls]+messages+([log[:2048]] if isinstance(log,str) else [])))
    known_429=cls.rsplit(".",1)[-1]=="SearxEngineTooManyRequestsException"
    if cse and fn=="_cse_token":
        stage="token_bootstrap"
        mechanism="http_429" if known_429 else "http_or_token_parse"
    elif cse and fn=="response":
        stage="element_response_parser"
        mechanism="json_error_429" if known_429 else "element_parse_or_api_error"
    elif parts[-4:]==["searx","search","processors","online.py"]:
        stage="element_http_or_processor"
        # An online processor frame by itself does not prove which HTTP
        # request failed. Only the exact pinned request-send frame does.
        mechanism="http_429" if known_429 and fn=="_send_http_request" else "transport_or_processor"
    else:
        stage="unknown"
        mechanism="not_distinguished"
    result={"stage":stage,"mechanism":mechanism,"reason":reason}
    # Percentage is rounded in upstream metrics; not an event count.
    percentage=row.get("percentage")
    if type(percentage) is int and 0<=percentage<=1000000 and percentage%5==0:
        result["rounded_percentage"]=percentage
    if type(row.get("secondary")) is bool:
        result["secondary"]=row["secondary"]
    return result

def cse_metrics(payload):
    if not isinstance(payload,dict):
        raise ValueError("invalid_engine_metrics")
    out={}
    for name in CSE_ENGINES:
        rows=payload.get(name,[])
        if not isinstance(rows,list):
            raise ValueError("invalid_engine_metrics")
        unique={}
        for row in rows[:100]:
            item=cse_context(row)
            if item is not None:
                key=(item["stage"],item["mechanism"],item["reason"],item.get("secondary",False),item.get("rounded_percentage",-1))
                unique[key]=item
        out[name]={"retained_contexts":len(rows),"observations":[unique[k] for k in sorted(unique)]}
    return out

def cse_assessment(metrics):
    """Report observed mechanisms, never infer an upstream quota or current ban."""
    out={}
    for name in CSE_ENGINES:
        row=metrics[name]
        observations=row["observations"]
        mechanisms=sorted({x["mechanism"] for x in observations if x["reason"]=="rate_limited"})
        known=sorted({x["mechanism"] for x in observations if x["reason"]=="rate_limited" and x.get("secondary") is not True and x["mechanism"] in ("http_429","json_error_429")})
        phases=sorted({x["stage"] for x in observations if x["reason"]=="rate_limited"})
        out[name]={"rate_limit_observed":bool(mechanisms),
                   "observed_phases":phases,"confirmed_mechanisms":known,
                   "attribution":"confirmed_context" if known else "not_distinguished" if mechanisms else "no_retained_rate_limit_context",
                   "current_suspension":"unknown","quota_scope":"unknown"}
    return out

def cse_settings_context(config):
    """Describe configured policy, not hidden runtime suspension state."""
    from .policy import installed_video_pool
    if not isinstance(config,dict):
        return {"configuration":"unavailable","metrics_enabled":"unknown","configured_suspend_seconds":None}
    general=config.get("general",{})
    search=config.get("search",{})
    if not isinstance(general,dict) or not isinstance(search,dict):
        return {"configuration":"unrecognized","metrics_enabled":"unknown","configured_suspend_seconds":None}
    try:
        installed_video_pool(config)
        recognized=True
    except (ValueError,TypeError,KeyError):
        recognized=False
    enabled=general.get("enable_metrics",PINNED_DEFAULT_METRICS if recognized else None)
    suspended=search.get("suspended_times",{})
    seconds=suspended.get("SearxEngineTooManyRequests",PINNED_DEFAULT_SUSPEND_SECONDS if recognized else None) if isinstance(suspended,dict) else None
    return {"configuration":"recognized_generated_settings" if recognized else "unrecognized",
            "metrics_enabled":enabled if type(enabled) is bool else "unknown",
            "configured_suspend_seconds":seconds if type(seconds) is int and 0<=seconds<=86400 else None,
            "scope":"configured_settings_not_runtime_cooldown"}

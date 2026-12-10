"""Conservative origin freshness hints for bounded same-chat snapshots.
No raw response headers, cookies, or validators are exposed to the AI.
This is not a shared HTTP cache or a conditional request implementation.
"""
from email.utils import parsedate_to_datetime
import re
import time
from urllib.parse import urlsplit

MAX_TTL=120

def origin_ttl(headers,url,now=None):
    """Only store a successful extraction while its origin permits reuse."""
    now=time.time() if now is None else now
    by_name={}
    for k,v in headers:
        k=k.lower()
        if k not in ("cache-control","vary","age","date","expires","pragma","set-cookie"):
            continue
        if not isinstance(v,str) or len(v)>8192:
            return 0
        by_name.setdefault(k,[]).append(v)
    if "set-cookie" in by_name:
        return 0
    vary={x.strip().lower() for v in by_name.get("vary",[]) for x in v.split(",") if x.strip()}
    if not vary<={"accept","accept-encoding","user-agent"}:
        return 0
    if any("no-cache" in v.lower() for v in by_name.get("pragma",[])):
        return 0
    directives={}
    for val in by_name.get("cache-control",[]):
        for part in val.split(","):
            key,sep,value=part.strip().lower().partition("=")
            if not key:
                continue
            if key in directives and directives[key]!=value:
                return 0
            directives[key]=value
    if set(directives)&{"no-store","no-cache","private"}:
        return 0
    def number(v):
        if not re.fullmatch(r"[0-9]{1,10}",v):
            raise ValueError("invalid_age")
        return int(v)
    try:
        ages=by_name.get("age",[])
        age=max(map(number,ages),default=0)
        dates=by_name.get("date",[])
        if dates:
            age=max(age,max(0,int(now-parsedate_to_datetime(dates[0]).timestamp())))
        limits=[number(directives[k]) for k in ("max-age","s-maxage") if k in directives]
        if limits:
            return max(0,min(MAX_TTL,min(limits)-age))
        if by_name.get("expires"):
            expiry=parsedate_to_datetime(by_name["expires"][0]).timestamp()
            return max(0,min(MAX_TTL,int(expiry-now)))
    except (ValueError,TypeError,OverflowError,IndexError):
        return 0
    if "must-revalidate" in directives or "proxy-revalidate" in directives or urlsplit(url).query:
        return 0
    return max(0,MAX_TTL-age)

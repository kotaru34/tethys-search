"""Unprivileged offline extraction job; all web access is via a bound Unix broker."""
from datetime import datetime,timezone
import json
import os
import socket
import sys
import time

from .fetch_policy import FetchError,PROFILES,target
from .fetch_extract import extract,MODES,DEFAULT_CHARS,MAX_CHARS
from .fetch_broker import request
from .fetch_browser import render

def validate_job(row):
    if not isinstance(row,dict) or set(row)-{"url","profile","mode","max_chars"} or not {"url","profile"}<=set(row):
        raise FetchError("invalid_job")
    profile=row["profile"]
    mode=row.get("mode","auto")
    size=row.get("max_chars",DEFAULT_CHARS)
    if mode not in MODES or type(size) is not int or not 1000<=size<=MAX_CHARS:
        raise FetchError("invalid_job")
    url=target(row["url"],profile).url
    return {"url":url,"profile":profile,"mode":mode,"max_chars":size}

def assert_offline():
    if os.geteuid()==0 or {n for _,n in socket.if_nameindex()}!={"lo"}:
        raise FetchError("offline_namespace_required")

def fetch_job(row,path,executable=None):
    row=validate_job(row)
    start=time.monotonic()
    profile=row["profile"]
    mode=row["mode"]
    result={"schema_version":"1.0","profile":profile,
            "retrieved_at":datetime.now(timezone.utc).isoformat(),"status":"unavailable"}
    try:
        initial=request(path,row["url"])
        result.update(url=initial["url"],http_status=initial["http_status"],redirects=initial["redirects"])
        status=initial["http_status"]
        if status!=200:
            result["status"]="rate_limited" if status==429 else "blocked" if status in (401,403,451) else "unavailable"
            result["error"]="http_status"
            return result
        content_type=initial["headers"].get("content-type","")
        static=extract(initial["body"],content_type,initial["url"],profile,mode,row["max_chars"])
        ttl=initial.get("cache_ttl",0)
        # Cause-gated escalation. A challenge gate is executable, so it reaches the browser
        # lane even when the text is too short to look like an app shell. A session-state
        # interstitial does not: rendering there repeats the same answer.
        use_browser=mode=="rendered" or (mode=="auto" and (static["dynamic_candidate"] or static.get("challenge_gate")))
        if use_browser:
            started_with_challenge_gate=bool(static.get("challenge_gate"))
            started_with_challenge_gate=bool(static.get("challenge_gate"))
            try:
                raw,stats=render(initial,profile,path,executable)
                rendered=extract(raw,"text/html; charset=utf-8",initial["url"],profile,"auto",row["max_chars"])
                rendered["method"]="chromium+"+rendered["method"]
                result["render"]=stats
                ttl=min(ttl,stats.get("cache_ttl",0))
                # Prefer useful static content over a degraded render. Explicit
                # rendered mode still reports that the page was not usable.
                if rendered.get("interstitial") or not rendered["markdown"] or (
                    mode=="auto" and len(rendered["markdown"].strip())<=len(static["markdown"].strip())
                    and not rendered.get("media_assets")
                ):
                    if mode=="rendered":
                        static=rendered
                    else:
                        static["warnings"].append("render_no_improvement")
                        result["status"]="partial"
                else:
                    static=rendered
                    if started_with_challenge_gate:
                        static["warnings"].append("challenge_gate_solved")
                        static["escalated_gate"] = True
                    if started_with_challenge_gate:
                        static["warnings"].append("challenge_gate_solved")
            except FetchError as exc:
                if mode=="rendered" or not static["markdown"]:
                    result.update(error=exc.code,status="unavailable")
                    return result
                static["warnings"].append("render_"+exc.code)
                result["status"]="partial"
            except Exception:
                if mode=="rendered" or not static["markdown"]:
                    result.update(error="chromium_failed",status="unavailable")
                    return result
                static["warnings"].append("chromium_failed")
                result["status"]="partial"
        static.pop("dynamic_candidate",None)
        static.pop("challenge_gate",None)
        result.update(static,content_type=content_type.split(";",1)[0].lower()[:100],
                      cache_ttl_seconds=ttl if type(ttl) is int and 0<=ttl<=120 else 0)
        if static.get("interstitial"):
            result.update(status="insufficient",error="access_interstitial",cache_ttl_seconds=0)
        elif not result["markdown"]:
            result.update(status="insufficient",error="no_extracted_text")
        elif result["status"]!="partial":
            result["status"]="ok"
        return result
    except FetchError as exc:
        result["error"]=exc.code
        result["status"]="blocked" if exc.code in ("destination_blocked","ipv6_unsupported",
             "ipv6_or_invalid_address","port_blocked","onion_requires_tor","onion_boundary",
             "https_downgrade","tracker_domain","tracker_path","ambiguous_ipv4","invalid_url") else "unavailable"
        return result
    finally:
        result["elapsed_ms"]=round((time.monotonic()-start)*1000)

def main():
    if len(sys.argv)!=3:
        return 2
    try:
        assert_offline()
        data=sys.stdin.buffer.read(16385)
        if len(data)>16384:
            raise FetchError("invalid_job")
        row=json.loads(data)
        result=fetch_job(row,sys.argv[1],sys.argv[2] or None)
    except FetchError as exc:
        result={"status":"unavailable","error":exc.code}
    except Exception:
        result={"status":"unavailable","error":"offline_job_failed"}
    # UTF-8 keeps the larger bounded extraction under the existing 1 MiB
    # operator pipe limit, even for CJK or astral characters.
    print(json.dumps(result,ensure_ascii=False,separators=(",",":")),flush=True)
    return 0

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Read-only comparison of native Ahmia and its ordinary public search form."""
import argparse
from collections import Counter
import fcntl
from html.parser import HTMLParser
import json
import os
import re
import stat
import subprocess
import sys
import time
from urllib.parse import parse_qs,urlencode,urlsplit
import c006_profile_visual_followup as baseline
from c006_c007_product_migrate import p,m,batch,remote
import c006_c007_product_migrate as product
import c004_profile_quality_migrate as quality
import c006_profile_visual_migrate as visual
from tethys_quality.profile_search import compile_search,root_request,execute,seal_matches
from tethys_quality.measure import normalize,public_reference
from tethys_evidence.visual_normalize import clean_text
from tethys_remote.quality import url_key

LIVE=baseline.LIVE
ROOT=batch.ROOT
BASE="http://juhanurmihxlp77nkq76byazcldy2hlmovfu2epvl5ankdibsot4csyd.onion"
CASES=(("control","Tor Project","en"),("independent","Debian","en"))
BLOCKED={"access_denied","rate_limited","challenge","suspended_unknown"}
LIMIT=1024*1024

def raw_counts(payload):
    rows=payload["results"]
    p.require(isinstance(rows,list),"search_schema")
    counts=Counter()
    seen=set()
    for hit in rows[:100]:
        if not isinstance(hit,dict):
            counts["malformed"]+=1
            continue
        names=hit.get("engines",[])
        names={x for x in names[:32] if isinstance(x,str)} if isinstance(names,list) else set()
        if isinstance(hit.get("engine"),str):
            names.add(hit["engine"])
        if names!={"ahmia"}:
            counts["foreign_engine"]+=1
            continue
        url=public_reference(hit.get("url"),onion_only=True)
        if not url:
            counts["invalid_or_nononion_url"]+=1
            continue
        title=clean_text(hit.get("title"),300)
        if not title:
            counts["empty_title"]+=1
            continue
        key=url_key(url)
        if key in seen:
            counts["duplicate"]+=1
            continue
        seen.add(key)
        counts["admitted"]+=1
    return {"raw_rows":len(rows),"sampled_rows":min(100,len(rows)),
            "classification":dict(sorted(counts.items()))}

def native_probe(request,q,lang):
    row={"operation":"search","profile":"tor","category":"onion","query":q,"language":lang,"max_results":10}
    params=compile_search(row)[-1]
    began=time.monotonic()
    code,mime,raw=request("tor",params)
    report={"http_status":code,"elapsed_ms":round((time.monotonic()-began)*1000)}
    if code!=200 or mime!="application/json" or type(raw) is not bytes or not 1<=len(raw)<=4*LIMIT:
        return report|{"classification":"worker_http_failure","stop":True}
    payload=json.loads(raw)
    p.require(isinstance(payload,dict) and isinstance(payload.get("results"),list),"search_schema")
    counts=raw_counts(payload)
    normalized,meta=normalize(payload,{"ahmia"},"onion",onion_only=True)
    # Run the existing public pipeline against these exact bytes, without
    # another provider request. Never output rows, URLs or search terms.
    out=execute(row,lambda *_:(code,mime,raw),admitted=("tor",))
    failures=meta["engine_failures"]
    report.update(counts,normalized_rows=len(normalized),returned_rows=len(out.get("results",[])),
                  status=out["status"],engine_failures=failures,engines_returned=meta["engines_returned"])
    stop=bool(failures or meta["errors"] or out["status"] in ("blocked","unavailable","rate_limited","unsupported","invalid_request"))
    if counts["raw_rows"] and not normalized:
        reason="normalization_dropped_all"
    elif normalized and not report["returned_rows"]:
        reason="ranking_dropped_all"
    elif report["returned_rows"]:
        reason="content_observed"
    elif stop:
        reason="engine_failure"
    else:
        reason="empty_at_searxng"
    return report|{"diagnosis":reason,"stop":stop}

class Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.form=False
        self.tokens=[]
        self.result_rows=0
        self.exact_rows=0
        self.result_depth=0
        self.redirect_links=0
        self.valid_links=0
        self.result_page=False
        self.explicit_empty=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        ident=a.get("id")
        if ident=="ahmiaResultsPage":
            self.result_page=True
        if ident=="noResults":
            self.explicit_empty=True
        if tag=="form":
            self.form=ident=="searchForm"
        if tag=="input" and self.form and a.get("type")=="hidden":
            name,value=a.get("name"),a.get("value")
            if isinstance(name,str) and isinstance(value,str) and re.fullmatch(r"[a-f0-9]{6}",name) and re.fullmatch(r"[a-f0-9]{6}",value):
                self.tokens.append((name,value))
        if tag=="li":
            if self.result_depth:
                self.result_depth+=1
            elif "result" in (a.get("class") or "").split():
                self.result_rows+=1
                self.exact_rows+=int(a.get("class")=="result")
                self.result_depth=1
        if tag=="a" and self.result_depth and isinstance(a.get("href"),str):
            try:
                values=parse_qs(urlsplit(a["href"]).query,max_num_fields=100).get("redirect_url",[])
            except ValueError:
                return
            if len(values)==1:
                self.redirect_links+=1
                self.valid_links+=int(public_reference(values[0],onion_only=True) is not None)
    def handle_endtag(self,tag):
        if tag=="form":
            self.form=False
        elif tag=="li" and self.result_depth:
            self.result_depth-=1

def parse_page(raw):
    p.require(type(raw) is bytes and 1<=len(raw)<=LIMIT,"html_budget")
    page=Page()
    page.feed(raw.decode("utf-8",errors="replace"))
    page.close()
    return page

def direct_probe(get,q):
    # A separate ordinary fresh-token search, only if the existing
    # SearXNG path returned an unexplained empty result. Honor HTTP errors
    # and redirects; do not retry an access refusal or a challenge.
    began=time.monotonic()
    code,raw=get(BASE+"/")
    report={"home_http_status":code,"search_http_status":None,"fresh_form_token":False}
    if code!=200:
        return report|{"diagnosis":"home_not_available"}
    page=parse_page(raw)
    if len(page.tokens)!=1:
        return report|{"diagnosis":"normal_form_token_unobserved"}
    report["fresh_form_token"]=True
    name,value=page.tokens[0]
    code,raw=get(BASE+"/search/?"+urlencode({"q":q,name:value}))
    report["search_http_status"]=code
    report["elapsed_ms"]=round((time.monotonic()-began)*1000)
    if code!=200:
        return report|{"diagnosis":"search_http_response"}
    page=parse_page(raw)
    reason=("direct_valid_results" if page.valid_links else
            "direct_explicit_empty" if page.explicit_empty else
            "direct_result_page_without_valid_links" if page.result_page else
            "direct_unrecognized_page")
    return report|{"diagnosis":reason,"result_page":page.result_page,"explicit_empty":page.explicit_empty,
        "html_result_rows":page.result_rows,"pinned_xpath_rows":page.exact_rows,
        "redirect_links":page.redirect_links,"valid_onion_links":page.valid_links}

def get_in_tor(c,url):
    # Fixed ordinary Ahmia endpoints; token and public fixture term go
    # through stdin rather than curl's process arguments. Existing C004
    # Tor namespace and SOCKS policy, no redirects or route changes.
    p.require(url==BASE+"/" or url.startswith(BASE+"/search/?"),"diagnostic_url")
    p.require(not any(x in url for x in ('"','\\','\r','\n')) and len(url)<2048,"diagnostic_url")
    proxy="socks5h://"+c.c4cfg.TRANSIT["tor"][1]+":9050"
    r=c.c4rt.nex(c.c4cfg.NS["tor"],"curl","-q","--silent","--show-error","--ipv4",
          "--connect-timeout","8","--max-time","25","--max-filesize",str(LIMIT),
          "--noproxy","","--proxy",proxy,"--write-out","\n%{http_code}","--config","-",
          data=('url = "'+url+'"\n').encode("ascii"),timeout=30,check=False)
    if r.returncode:
        return 0,b""
    body,sep,code=r.stdout.rpartition(b"\n")
    p.require(sep and re.fullmatch(rb"[0-9]{3}",code) and len(body)<=LIMIT,"html_response")
    return int(code),body

def observations(request,get):
    result={}
    direct=None
    for label,q,lang in CASES:
        trial=native_probe(request,q,lang)
        result[label]=trial
        if trial["stop"]:
            break
        if trial.get("diagnosis")=="empty_at_searxng" and direct is None:
            direct=direct_probe(get,q)
            result["fresh_form"]=direct
            if direct["diagnosis"] in ("home_not_available","normal_form_token_unobserved","search_http_response","direct_unrecognized_page"):
                break
    return result

def run(revision,report):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.clean_repo(ROOT,revision)
    allowed={"CHECKPOINT.md","README.md","scripts/c006_profile_visual_followup.py","scripts/c004_onion_diagnostic.py"}
    changed=set(m.git(ROOT,"diff","--name-only",LIVE,revision).splitlines())
    p.require("scripts/c004_onion_diagnostic.py" in changed and all(x in allowed or x.startswith(("docs/","tests/")) for x in changed),"diagnostic_scope")
    c=batch.trusted_candidate(revision)
    values,old_c003,inv,before,receipt,meta,candidate=visual.accepted(c)
    path=visual.directory(LIVE)
    _,data=visual.load(path,LIVE,before,inv)
    r=json.loads(remote.inspect.read(path/"result.json",65536))
    p.require(r.get("revision")==LIVE and r.get("status") in ("profile_visual_ready_provider_review","profile_visual_ready_native_update_pending")
        and set(r.get("checks",{}))==baseline.EXPECTED and all(v is True for v in r["checks"].values()),"accepted_visual_receipt")
    visual.installed(c,LIVE,values,old_c003,data,receipt,inv,meta,candidate)
    report["checks"]["accepted_baseline"]=True
    admission=quality.admission(data)
    with c.lock():
        p.idle(c)
        p.require(seal_matches(c,admission),"profile_runtime_unverified")
        def request(role,params):
            p.require(seal_matches(c,admission),"profile_runtime_unverified")
            result=root_request(c,role,params)
            p.require(seal_matches(c,admission),"profile_runtime_unverified")
            return result
        def get(url):
            p.require(seal_matches(c,admission),"profile_runtime_unverified")
            result=get_in_tor(c,url)
            p.require(seal_matches(c,admission),"profile_runtime_unverified")
            return result
        report["probes"]=observations(request,get)
    visual.installed(c,LIVE,values,old_c003,data,receipt,inv,meta,candidate)
    report["checks"]["seal_current"]=True
    report["status"]="onion_diagnostic_observed"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C004OnionDiagnostic","revision":args.revision,"installed_revision":LIVE,
            "status":"diagnostic_failed","checks":{},"probes":{}}
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        fd=os.open(product.LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(args.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)):
            report["error"]=baseline.safe_code(str(exc))
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="onion_diagnostic_observed" else 1

if __name__=="__main__":
    sys.exit(main())

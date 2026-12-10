"""Measure browser resource exposure without downloading those resources."""
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit
import json
import re
from pathlib import Path

RESOURCE={"img":("src","srcset"),"source":("src","srcset"),"iframe":("src",),"script":("src",),
          "video":("src","poster"),"audio":("src",),"embed":("src",),"object":("data",),"track":("src",)}
LINK_REL={"stylesheet","preconnect","dns-prefetch","prefetch","preload","modulepreload","icon","manifest"}
URL_RE=re.compile(r"url\(\s*['\"]?(https?://[^)'\"\s]+|//[^)'\"\s]+)",re.I)

def origin(url):
    try:
        p=urlsplit(url)
        if p.scheme not in ("http","https") or not p.hostname or p.username or p.password:
            return None
        return p.scheme,p.hostname.casefold(),p.port or (443 if p.scheme=="https" else 80)
    except (ValueError,TypeError):
        return None

class Audit(HTMLParser):
    def __init__(self,base):
        super().__init__(convert_charrefs=True)
        self.base=base
        self.local=origin(base)
        if self.local is None:
            raise ValueError("invalid_origin")
        self.counts=Counter()
        self.style=False
    def resource(self,value,kind,tag):
        if not isinstance(value,str):
            return
        value=value.strip()
        if not value:
            return
        try:
            dest=origin(urljoin(self.base,value))
        except ValueError:
            return
        if dest and dest!=self.local:
            self.counts[kind+"_"+tag]+=1
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="style":
            self.style=True
        for key in RESOURCE.get(tag,()):
            v=a.get(key)
            if key=="srcset" and isinstance(v,str):
                # Count externally addressed candidates, not data URIs.
                for part in v.split(",")[:64]:
                    bits=part.strip().split()
                    if bits and bits[0].startswith(("http://","https://","//")):
                        self.resource(bits[0],"markup",tag)
            else:
                self.resource(v,"markup",tag)
        for key in ("data-src","data-srcset","data-original","data-url"):
            if tag in RESOURCE and isinstance(a.get(key),str):
                if key=="data-srcset":
                    for part in a[key].split(",")[:64]:
                        bits=part.strip().split()
                        if bits and bits[0].startswith(("http://","https://","//")):
                            self.resource(bits[0],"lazy",tag)
                else:
                    self.resource(a[key],"lazy",tag)
        if tag=="link" and LINK_REL&set((a.get("rel") or "").lower().split()):
            self.resource(a.get("href"),"markup","link")
        for value in URL_RE.findall(a.get("style") or "")[:64]:
            self.resource(value,"markup","css")
    def handle_endtag(self,tag):
        if tag=="style":
            self.style=False
    def handle_data(self,data):
        if self.style:
            for value in URL_RE.findall(data)[:64]:
                self.resource(value,"markup","css")

def html_audit(raw,base):
    if not isinstance(raw,bytes) or len(raw)>4*1024*1024:
        raise ValueError("html_budget")
    p=Audit(base)
    p.feed(raw.decode("utf-8","replace"))
    p.close()
    return {"scope":"html_references_only_not_network_capture","external_counts":dict(sorted(p.counts.items())),
            "external_references":sum(p.counts.values())}

def har_audit(raw,base):
    """Summarize locally exported HAR, no URLs, query strings, headers,
    cookies, IPs, request bodies or hostnames in the receipt.
    """
    if not isinstance(raw,bytes) or len(raw)>32*1024*1024:
        raise ValueError("har_budget")
    own=origin(base)
    if own is None:
        raise ValueError("invalid_origin")
    rows=json.loads(raw)["log"]["entries"]
    if not isinstance(rows,list) or len(rows)>20000:
        raise ValueError("har_entries")
    types={"document","image","media","font","stylesheet","script","xhr","fetch","websocket","other","ping","preflight"}
    counts=Counter()
    destinations=set()
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("request"),dict):
            continue
        dest=origin(row["request"].get("url"))
        if dest is None or dest==own:
            continue
        typ=str(row.get("_resourceType","other")).lower()
        counts[typ if typ in types else "other"]+=1
        destinations.add(dest)
    return {"scope":"HAR_all_external_entries_including_user_navigation","external_requests":sum(counts.values()),
            "external_origin_count":len(destinations),"external_types":dict(sorted(counts.items())),
            "limitations":["not_packet_capture","HAR_may_omit_DNS_cache_or_background_traffic","external_document_may_be_intentional_navigation"]}

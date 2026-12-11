"""Aggregate-only compatibility audit, never retrieves an image."""
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import urlsplit
from tethys_evidence.gateway_contract import public_image_url,ContractError
from tethys_evidence.thumbnail_policy import thumbnail_target,ThumbnailPolicyError

MAX_ROWS=200
MAX_HTML=4*1024*1024
ENGINES=("bing images","google cse images")
FIELDS=("thumbnail_src","img_src")

def classify(value):
    if not isinstance(value,str) or not value:
        return "missing"
    if len(value)>2048:
        return "url_length"
    if value.startswith("data:"):
        return "inline_data"
    normalized="https:"+value if value.startswith("//") else value
    try:
        p=urlsplit(normalized)
        if p.username is not None or p.password is not None:
            return "credentials"
        if p.scheme not in ("http","https") or not p.hostname:
            return "unsupported_scheme"
        if p.scheme!="https":
            return "http"
        if p.fragment or "#" in normalized:
            return "fragment"
        if p.query or "?" in normalized:
            return "query"
        public_image_url(normalized)
        return "syntax_admitted"
    except (ValueError,TypeError,UnicodeError,ContractError):
        return "destination_or_syntax_denied"

def audit_results(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get("results"),list):
        raise ValueError("invalid_search_schema")
    rows=payload["results"]
    out={name:{k:Counter() for k in (*FIELDS,"effective_thumbnail")} for name in (*ENGINES,"other","all")}
    candidate={name:Counter() for name in out}
    rejected={name:Counter() for name in out}
    count=0
    for row in rows[:MAX_ROWS]:
        if not isinstance(row,dict):
            continue
        if not any(k in row for k in FIELDS):
            continue
        engines=row.get("engines",[])
        if not isinstance(engines,list):
            engines=[]
        names=[e for e in ENGINES if e in engines or e==row.get("engine")]
        names=names or ["other"]
        fields={k:classify(row.get(k)) for k in FIELDS}
        selected=row.get("thumbnail_src") or row.get("img_src")
        fields["effective_thumbnail"]=classify(selected)
        reason=None
        try:
            normalized="https:"+selected if isinstance(selected,str) and selected.startswith("//") else selected
            _,kind=thumbnail_target(normalized)
        except ThumbnailPolicyError as exc:
            kind="not_admitted"
            reason=exc.reason
        except (ValueError,TypeError,UnicodeError):
            kind="not_admitted"
            reason="url_or_query_invalid"
        for name in (*names,"all"):
            candidate[name][kind]+=1
            if reason:
                rejected[name][reason]+=1
            for k,v in fields.items():
                out[name][k][v]+=1
        count+=1
    return {"scope":"syntactic_coverage_only_no_dns_or_fetch","rows_examined":min(len(rows),MAX_ROWS),
            "image_rows":count,"input_truncated":len(rows)>MAX_ROWS,
            "candidate_rejection_classes":{name:dict(sorted(v.items())) for name,v in rejected.items()},
            "candidate_thumbnail_classes":{name:dict(sorted(v.items())) for name,v in candidate.items()},
            "coverage":{name:{k:dict(sorted(v.items())) for k,v in counts.items()} for name,counts in out.items()}}

class MediaAudit(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.counts=Counter()
    def classify(self,value,kind):
        if not isinstance(value,str) or not value:
            return
        try:
            p=urlsplit(value.strip())
            if p.scheme in ("http","https") or value.strip().startswith("//"):
                self.counts[kind+"_external"]+=1
            elif p.scheme=="data":
                self.counts[kind+"_inline"]+=1
            elif not p.scheme and not p.netloc and p.path=="/image":
                self.counts[kind+"_native_proxy"]+=1
            elif not p.scheme and not p.netloc:
                self.counts[kind+"_relative"]+=1
            else:
                self.counts[kind+"_other"]+=1
        except ValueError:
            self.counts[kind+"_invalid"]+=1
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("img","source","video","audio","iframe","script","embed","input"):
            self.classify(a.get("src"),"automatic")
            self.classify(a.get("poster"),"automatic")
            self.classify(a.get("data-src"),"deferred")
            # srcset can contain comma-bearing data URLs; report presence
            # without pretending this is a full browser parser or HAR.
            if a.get("srcset") or a.get("data-srcset"):
                self.counts["srcset_requires_browser_review"]+=1
        if tag=="object":
            self.classify(a.get("data"),"automatic")
        if tag=="link":
            self.classify(a.get("href"),"automatic")
        if a.get("style"):
            self.counts["inline_style_requires_review"]+=1

def audit_markup(html):
    if not isinstance(html,str) or len(html.encode("utf-8"))>MAX_HTML:
        raise ValueError("html_budget")
    parser=MediaAudit()
    parser.feed(html)
    parser.close()
    return {"scope":"static_markup_only_not_browser_network_capture","counts":dict(sorted(parser.counts.items()))}

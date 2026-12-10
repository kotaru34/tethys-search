"""Normal provider-issued consent form and per-job Google cookie jar.
No generated consent cookie, login, challenge solving or persistent session.
"""
from html.parser import HTMLParser
from http.cookiejar import CookieJar,DefaultCookiePolicy
from urllib.request import Request
from urllib.parse import urljoin,urlsplit,urlencode,parse_qsl
import re
from tethys_search.fetch_policy import FetchError,target

CONSENT_HOST="consent.google.com"
CONSENT_GET=("/","/m","/dl","/ml")
SAVE="https://consent.google.com/save"
REJECT_LABELS={"reject all","reject optional cookies","alle ablehnen","усі відхилити","відхилити всі","tout refuser","rechazar todo","rifiuta tutto","odrzuć wszystko"}
MAX_FORM=32768
NAME=re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")

def consent_location(base,raw):
    if not isinstance(raw,str) or not 1<=len(raw)<=8192:
        raise FetchError("provider_consent_schema")
    t=target(urljoin(base,raw),"standard")
    p=urlsplit(t.url)
    if t.scheme!="https" or t.host!=CONSENT_HOST or p.path not in CONSENT_GET or p.fragment:
        raise FetchError("provider_consent_schema")
    return t.url

class Session:
    def __init__(self):
        self.jar=CookieJar(DefaultCookiePolicy(
            allowed_domains=("google.com",".google.com","www.google.com","lens.google.com","consent.google.com"),
            strict_ns_domain=DefaultCookiePolicy.DomainStrictNonDomain))
    def headers(self,url):
        req=Request(url)
        self.jar.add_cookie_header(req)
        cookie=req.get_header("Cookie")
        if cookie is not None and len(cookie)>8192:
            raise FetchError("provider_cookie_budget")
        return {"Cookie":cookie} if cookie else {}
    def receive(self,url,response):
        self.jar.extract_cookies(response,Request(url))
        if len(self.jar)>24 or any(len(c.value)>4096 for c in self.jar):
            raise FetchError("provider_cookie_budget")

class Forms(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms=[]
        self.current=None
        self.button=None
        self.challenge=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="form":
            if self.current is not None or len(self.forms)>=8:
                raise FetchError("provider_consent_schema")
            self.current={"action":a.get("action") or "","method":(a.get("method") or "").lower(),
                          "hidden":[],"buttons":[],"unsupported":False}
            if "captcha" in self.current["action"].casefold() or "/sorry/" in self.current["action"]:
                self.challenge=True
        if self.current is None:
            return
        if "disabled" in a:
            return
        if tag=="input":
            typ=(a.get("type") or "text").casefold()
            name=a.get("name")
            value=a.get("value") or ""
            if typ=="hidden":
                if not isinstance(name,str) or not NAME.fullmatch(name) or len(value)>8192 or len(self.current["hidden"])>=32:
                    raise FetchError("provider_consent_schema")
                self.current["hidden"].append((name,value))
            elif typ=="submit":
                if len(self.current["buttons"])>=16:
                    raise FetchError("provider_consent_schema")
                self.current["buttons"].append((a.get("aria-label") or value,name,value))
            elif name:
                # Unnamed controls are not successful form fields.
                self.current["unsupported"]=True
        if tag=="button":
            if self.button is not None:
                raise FetchError("provider_consent_schema")
            if (a.get("type") or "submit").casefold()=="submit":
                if any(k in a for k in ("formaction","formmethod","formenctype")):
                    self.current["unsupported"]=True
                self.button=[a.get("aria-label") or "",a.get("name"),a.get("value") or "",[]]
        if tag in ("select","textarea") and a.get("name"):
            self.current["unsupported"]=True
    def handle_data(self,data):
        if self.button is not None and len(self.button[3])<32:
            self.button[3].append(data[:200])
    def handle_endtag(self,tag):
        if tag=="button" and self.current is not None and self.button is not None:
            label,name,value,body=self.button
            if len(self.current["buttons"])>=16:
                raise FetchError("provider_consent_schema")
            self.current["buttons"].append((label or " ".join(body),name,value))
            self.button=None
        if tag=="form" and self.current is not None:
            self.forms.append(self.current)
            self.current=None
            self.button=None

CONSENT_COUNTS=("forms","post_forms","save_forms","unsupported_forms","duplicate_fields",
                "continuation_missing","continuation_invalid","continuation_mismatch","continuation_equal",
                "reject_buttons","invalid_buttons","eligible_forms","hidden_fields","submit_buttons")
CONSENT_REASONS=("body_budget","parse_failed","challenge","no_unique_choice","selected","selected_first_reject")

def safe_consent_schema(info):
    if not isinstance(info,dict):
        return {}
    out={k:info[k] for k in CONSENT_COUNTS if type(info.get(k)) is int and 0<=info[k]<=512}
    if info.get("outcome") in CONSENT_REASONS:
        out["outcome"]=info["outcome"]
    return out

def same_result(a,b):
    # Only use after result_location validation of both destinations.
    # Percent encoding and order may differ, but query values and their
    # multiplicities, host and path must be the same. Never drop tokens.
    try:
        x,y=urlsplit(a),urlsplit(b)
        if (x.scheme,x.netloc,x.path)!=(y.scheme,y.netloc,y.path):
            return False
        for p in (x,y):
            if re.search(r"%(?![0-9a-fA-F]{2})",p.query):
                return False
        return sorted(parse_qsl(x.query,keep_blank_values=True,errors="strict",max_num_fields=100))==sorted(parse_qsl(y.query,keep_blank_values=True,errors="strict",max_num_fields=100))
    except (ValueError,TypeError,UnicodeError):
        return False

def submission(raw,page_url,expected_result,diagnostic=None):
    from .lens import result_location
    diag=diagnostic if isinstance(diagnostic,dict) else {}
    diag.update(dict.fromkeys(CONSENT_COUNTS,0))
    def fail(reason,code="provider_consent_schema"):
        diag["outcome"]=reason
        raise FetchError(code)
    if not isinstance(raw,bytes) or len(raw)>1024*1024:
        fail("body_budget")
    forms=Forms()
    try:
        forms.feed(raw.decode("utf-8","replace"))
        forms.close()
    except (FetchError,ValueError,TypeError,RecursionError):
        fail("parse_failed")
    diag["forms"]=len(forms.forms)
    if forms.challenge:
        fail("challenge","provider_challenge")
    choices=[]
    for f in forms.forms:
        diag["hidden_fields"]+=len(f["hidden"])
        diag["submit_buttons"]+=len(f["buttons"])
        if f["method"]!="post":
            continue
        diag["post_forms"]+=1
        if urljoin(page_url,f["action"])!=SAVE:
            continue
        diag["save_forms"]+=1
        if f["unsupported"]:
            diag["unsupported_forms"]+=1
            continue
        hidden=f["hidden"]
        if len({k for k,_ in hidden})!=len(hidden):
            diag["duplicate_fields"]+=1
            continue
        cont=[v for k,v in hidden if k=="continue"]
        if len(cont)!=1:
            diag["continuation_missing"]+=1
            continue
        try:
            actual=result_location(page_url,cont[0])
        except (FetchError,ValueError,TypeError):
            # One irrelevant form must not poison another valid form.
            diag["continuation_invalid"]+=1
            continue
        if not same_result(actual,expected_result):
            diag["continuation_mismatch"]+=1
            continue
        diag["continuation_equal"]+=1
        for label,name,value in f["buttons"]:
            if " ".join(label.casefold().split()) not in REJECT_LABELS:
                continue
            diag["reject_buttons"]+=1
            fields=list(hidden)
            if name:
                if not NAME.fullmatch(name) or name in dict(fields) or len(value)>4096:
                    diag["invalid_buttons"]+=1
                    continue
                fields.append((name,value))
            encoded=urlencode(fields).encode("ascii")
            if len(encoded)<=MAX_FORM:
                choices.append(encoded)
                diag["eligible_forms"]+=1
    if not choices:
        fail("no_unique_choice")
    # Each candidate independently passed exact endpoint, continuation and
    # explicit reject-label checks. Choose one ordinary provider-issued
    # reject control, unchanged. Never combine or resubmit forms.
    diag["outcome"]="selected" if len(choices)==1 else "selected_first_reject"
    return choices[0]

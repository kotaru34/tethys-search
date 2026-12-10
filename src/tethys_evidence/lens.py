"""Experimental Google Lens HTTP flow, adapted to the inspected public markup.
One sanitized JPEG POST, bounded result GETs and one normal consent form.
Per-job cookie jar only; no JS, CAPTCHA automation or arbitrary navigation.
"""
from html.parser import HTMLParser
from urllib.parse import urljoin,urlsplit,parse_qs
from tethys_search.fetch_policy import FetchError,target
from .visual_normalize import MAX_HTML,result_row,source_url,clean_text

UPLOAD="https://lens.google.com/v3/upload"
TAB={"product":"37","visual_similarity":"44","duplicate":"48"}
RESULT_HOSTS=("www.google.com","lens.google.com")
VOID=frozenset(("area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"))

def result_location(base,raw):
    if not isinstance(raw,str) or not 1<=len(raw)<=4096:
        raise FetchError("provider_redirect_blocked")
    t=target(urljoin(base,raw),"standard")
    p=urlsplit(t.url)
    if t.scheme!="https":
        raise FetchError("provider_redirect_blocked")
    if t.host=="consent.google.com" or "/consent" in p.path:
        raise FetchError("provider_consent_required")
    if t.host=="accounts.google.com" or "/signin" in p.path:
        raise FetchError("provider_login_required")
    if "/sorry/" in p.path or "captcha" in p.path.casefold():
        raise FetchError("provider_challenge")
    if t.host not in RESULT_HOSTS or p.path!="/search" or not p.query or p.fragment:
        raise FetchError("provider_redirect_blocked")
    # Reject generic Google text search redirects. Lens navigation must
    # carry provider-issued image-search state; never manufacture it.
    params=parse_qs(p.query,max_num_fields=100)
    if not any(k in params for k in ("vsrid","lns_surface","lns_mode","vsint","visual_query","gsessionid","image_url","sbi")) and not (t.host=="lens.google.com" and "p" in params):
        raise FetchError("provider_text_search_redirect")
    return t.url

def source(raw):
    # Decode only a known Google outbound-link wrapper; never visit it.
    if isinstance(raw,str):
        try:
            p=urlsplit(urljoin("https://www.google.com/",raw))
            if p.scheme=="https" and p.hostname=="www.google.com" and p.path=="/url" and not p.username and not p.password and p.port in (None,443):
                fields=parse_qs(p.query,max_num_fields=40)
                choices=fields.get("q",[])+fields.get("url",[])
                if len(choices)!=1 or not choices[0].startswith(("http://","https://")):
                    return None
                raw=choices[0]
        except ValueError:
            return None
    url=source_url(raw)
    if not url:
        return None
    p=urlsplit(url)
    h=p.hostname or ""
    if h in RESULT_HOSTS or h.endswith((".google.com",".gstatic.com",".googleusercontent.com")) or h in ("google.com","gstatic.com","googleusercontent.com"):
        return None
    if p.path.casefold().endswith((".jpg",".jpeg",".png",".webp",".gif",".avif",".svg")):
        return None
    return url

LENS_CLASSES=("LBcIee","ngTNl","YxbOwd","ZhosBf","Yt787")
LENS_COUNTS=("body_bytes","scripts","anchors","images","forms","json_scripts","known_cards","rows","titled_rows","source_rows")+LENS_CLASSES

def safe_lens_schema(info):
    # Fixed structural counters only, never raw page text, arbitrary classes,
    # links, query tokens, script contents, cookies or provider state.
    out={k:info[k] for k in LENS_COUNTS if type(info.get(k)) is int and 0<=info[k]<=MAX_HTML}
    if isinstance(info.get("tabs"),list):
        out["tabs"]=[k for k in TAB if k in info["tabs"]]
    if type(info.get("tab_verified")) is bool:
        out["tab_verified"]=info["tab_verified"]
    if info.get("requested_mode") in TAB:
        out["requested_mode"]=info["requested_mode"]
    return out

class LensParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.anchor=None
        self.title_depth=None
        self.title=[]
        self.rows=[]
        self.tabs={}
        self.flags=set()
        self.page_title=[]
        self.page_title_depth=None
        self.scripts=0
        self.known_cards=0
        self.anchors=0
        self.images=0
        self.forms=0
        self.json_scripts=0
        self.class_counts={k:0 for k in LENS_CLASSES}
        self.exact_card=None
        self.exact_title_depth=None
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        cls=set((attrs.get("class") or "").split())
        if len(self.stack)>256:
            raise FetchError("visual_schema_changed")
        for k in LENS_CLASSES:
            self.class_counts[k]+=int(k in cls)
        if tag=="img":
            self.images+=1
        if tag=="script":
            self.scripts+=1
            self.json_scripts+=int(attrs.get("type") in ("application/json","application/ld+json"))
        if tag=="form":
            self.forms+=1
            action=attrs.get("action") or ""
            if "/sorry/" in action or "captcha" in action.casefold():
                self.flags.add("challenge")
            if "consent.google" in action:
                self.flags.add("consent")
            if "accounts.google" in action:
                self.flags.add("login")
        if "YxbOwd" in cls and self.exact_card is None:
            self.exact_card={"depth":len(self.stack),"href":None,"title":[]}
        if self.exact_card is not None and "ZhosBf" in cls:
            self.exact_title_depth=len(self.stack)
        if tag=="a":
            self.anchors+=1
            href=attrs.get("href")
            if isinstance(href,str) and len(href)<=4096:
                try:
                    p=urlsplit(href)
                    if p.path=="/search":
                        tab=parse_qs(p.query,max_num_fields=100).get("udm",[])
                        if len(tab)==1 and tab[0] in TAB.values():
                            self.tabs.setdefault(tab[0],href)
                except ValueError:
                    pass
            if "ngTNl" in cls and self.exact_card is not None:
                self.known_cards+=1
                if self.exact_card["href"] is None:
                    self.exact_card["href"]=href
            elif cls.intersection(("LBcIee","ngTNl")):
                self.known_cards+=1
                self.anchor={"href":href,"kind":"duplicate" if "ngTNl" in cls else "visual_similarity","depth":len(self.stack)}
                self.title=[]
                self.title_depth=None
        if self.anchor is not None and cls.intersection(("Yt787","ZhosBf")):
            self.title_depth=len(self.stack)
        if tag=="title":
            self.page_title_depth=len(self.stack)
        if tag not in VOID:
            self.stack.append(tag)
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in VOID:
            self.handle_endtag(tag)
    def handle_data(self,data):
        if self.page_title_depth is not None and len(self.page_title)<32:
            self.page_title.append(data[:300])
        if self.anchor is not None and self.title_depth is not None and len(self.title)<64:
            self.title.append(data[:500])
        if self.exact_card is not None and self.exact_title_depth is not None and len(self.exact_card["title"])<64:
            self.exact_card["title"].append(data[:500])
    def handle_endtag(self,tag):
        if tag in VOID or tag not in self.stack:
            return
        i=len(self.stack)-1-self.stack[::-1].index(tag)
        if self.title_depth is not None and i<=self.title_depth:
            self.title_depth=None
        if self.page_title_depth is not None and i<=self.page_title_depth:
            self.page_title_depth=None
        if self.anchor is not None and i<=self.anchor["depth"]:
            if len(self.rows)<60:
                self.rows.append((self.anchor["href"],self.anchor["kind"],clean_text(" ".join(self.title))))
            self.anchor=None
            self.title_depth=None
        if self.exact_title_depth is not None and i<=self.exact_title_depth:
            self.exact_title_depth=None
        if self.exact_card is not None and i<=self.exact_card["depth"]:
            if len(self.rows)<60:
                self.rows.append((self.exact_card["href"],"duplicate",clean_text(" ".join(self.exact_card["title"]))))
            self.exact_card=None
            self.exact_title_depth=None
        del self.stack[i:]

def parse_page(raw,diagnostic=None):
    if not isinstance(raw,bytes) or len(raw)>MAX_HTML:
        raise FetchError("visual_body_budget")
    parser=LensParser()
    parser.feed(raw.decode("utf-8","replace"))
    parser.close()
    if diagnostic is not None:
        diagnostic.update(safe_lens_schema({"body_bytes":len(raw),"scripts":parser.scripts,
            "anchors":parser.anchors,"images":parser.images,"forms":parser.forms,
            "json_scripts":parser.json_scripts,"known_cards":parser.known_cards,
            "rows":len(parser.rows),"titled_rows":sum(bool(t) for _,_,t in parser.rows),
            "source_rows":sum(bool(source(h)) for h,_,_ in parser.rows),
            "tabs":[k for k,v in TAB.items() if v in parser.tabs],**parser.class_counts}))
    title=" ".join(parser.page_title).casefold()
    if "unusual traffic" in title or "captcha" in title or "challenge" in parser.flags:
        raise FetchError("provider_challenge")
    if "before you continue" in title or "consent" in parser.flags:
        raise FetchError("provider_consent_required")
    if "sign in" in title or "login" in parser.flags:
        raise FetchError("provider_login_required")
    return parser

def normalize(parser,mode,tab_verified=False):
    matches=[]
    hints=[]
    seen=set()
    for raw,kind,title in parser.rows:
        if mode=="duplicate" and (kind!="duplicate" or not tab_verified):
            continue
        if mode!="duplicate" and kind=="duplicate":
            continue
        # A visual tile on product tab is a provider reference, not a
        # verified merchant listing or evidence of exact item identity.
        kind="product" if mode=="product" and tab_verified else kind
        url=source(raw)
        if not title:
            continue
        if not url:
            if kind!="duplicate" and len(hints)<10:
                hints.append({"provider":"google_lens","match_type":"visual_similarity","provider_rank":len(hints)+1,"title":title,"identity_verified":False})
            continue
        if url in seen:
            continue
        seen.add(url)
        matches.append(result_row("google_lens",kind,len(matches)+1,url,title))
    if not matches and not hints:
        raise FetchError("visual_schema_changed")
    return {"status":"ok" if matches and (mode!="product" or tab_verified) else "partial",
            "matches":matches,"image_hints":hints,"source_evidence":[],
            "identity_verified":False,"direct_product_count":sum(x["match_type"]=="product" for x in matches),
            "similar_count":sum(x["match_type"]=="visual_similarity" for x in matches)}

def lens(transport,data,mode,trace):
    from .visual_transport import exchange,multipart
    from .lens_consent import Session,consent_location,submission,same_result,SAVE
    session=Session()
    def send(url,method,body=None,mime=None,trace=None):
        return exchange(transport,url,method,body,mime,trace,session=session)
    body,mime=multipart([("encoded_image",data,"image.jpg","image/jpeg")])
    url=UPLOAD
    status,loc,typ,raw=send(url,"POST",body,mime,trace)
    visited={url}
    gets=0
    consent_done=False
    def follow():
        nonlocal url,status,loc,typ,raw,gets,consent_done
        while status in (301,302,303):
            try:
                nxt=result_location(url,loc)
            except FetchError as exc:
                if exc.code!="provider_consent_required" or consent_done or url==UPLOAD:
                    raise
                # A normal interstitial following a result request. Consent
                # must return to the same already-issued Lens search URL.
                consent_url=consent_location(url,loc)
                consent_done=True
                expected=url
                code,_,kind,page=send(consent_url,"GET",trace=trace)
                if code!=200 or kind not in ("text/html","application/xhtml+xml"):
                    raise FetchError("provider_consent_schema")
                diagnostic={}
                if trace and trace[-1].get("method")=="GET" and trace[-1].get("http_status")==200:
                    trace[-1]["consent_schema"]=diagnostic
                form=submission(page,consent_url,expected,diagnostic)
                code,location,_,_=send(SAVE,"POST",form,"application/x-www-form-urlencoded",trace)
                if code not in (302,303) or not same_result(result_location(SAVE,location),expected):
                    raise FetchError("provider_consent_schema")
                # Exactly one revisit of the already-issued result URL.
                status,loc,typ,raw=send(expected,"GET",trace=trace)
                if status in (301,302,303):
                    raise FetchError("provider_consent_unresolved")
                continue
            if nxt in visited or gets>=3:
                raise FetchError("provider_redirect_budget")
            visited.add(nxt)
            gets+=1
            url=nxt
            status,loc,typ,raw=send(url,"GET",trace=trace)
        if status!=200:
            raise FetchError("provider_redirect_blocked")
        if typ not in ("text/html","application/xhtml+xml"):
            raise FetchError("provider_content_type")
    tab=TAB[mode]
    def parsed():
        verified=parse_qs(urlsplit(url).query,max_num_fields=100).get("udm")==[tab]
        diagnostic={"requested_mode":mode,"tab_verified":verified}
        if trace and trace[-1].get("http_status")==200:
            trace[-1]["lens_schema"]=diagnostic
        return parse_page(raw,diagnostic),verified
    follow()
    page,verified=parsed()
    if not verified and tab in page.tabs:
        nxt=result_location("https://www.google.com/",page.tabs[tab])
        if parse_qs(urlsplit(nxt).query,max_num_fields=100).get("udm")!=[tab] or nxt in visited or gets>=3:
            raise FetchError("provider_redirect_budget")
        url=nxt
        visited.add(url)
        gets+=1
        status,loc,typ,raw=send(url,"GET",trace=trace)
        follow()
        page,verified=parsed()
    return normalize(page,mode,verified)|{"http_status":200}

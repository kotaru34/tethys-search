"""C006: normalize explicit provider result structures, never infer exact identity."""
from html.parser import HTMLParser
import json
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from tethys_search.fetch_policy import FetchError,target
from .lookup import tokens

MODES=("duplicate","visual_similarity","product")
PROVIDERS=("bing_visual","yandex_cbir","google_lens")
MAX_HTML=4*1024*1024
MAX_PER_SECTION=60
# Fixed public schema vocabulary. Never expose raw page text, keys, URLs,
# tokens, OCR content or state values in diagnostics.
SCHEMA_SECTIONS={"cbirPreview":("imageWidth","imageHeight","imageExpired"),
                 "cbirNavigation":("menuItems",),
                 "cbirSites":("sites",),"cbirSitesList":("sites",),
                 "cbirSimilar":("thumbs","similarPageUrl"),
                 "cbirMarketProducts":("products","relatedProducts","moreButtonUrl"),
                 "cbirTags":("tags",),"cbirOcr":("plainText","hasText"),
                 "cbirBarcode":("barcodeDataList",),"cbirOtherSizes":("items",)}
SCHEMA_ROW_KEYS=("url","pageUrl","siteUrl","hostPageUrl","source","title","name","description","thumb","originalImage","link","product","image","domain")
SCHEMA_COUNTS=("body_bytes","state_attributes","state_objects","state_parse_errors","state_without_initial","scripts","forms","images_app_roots")
SCHEMA_FLAGS=("challenge","login","consent","preview_expired","preview_zero_width","preview_present")
TRACKING={"fbclid","gclid","yclid","msclkid"}

def clean_text(raw,limit=300):
    if not isinstance(raw,str):
        return ""
    return " ".join("".join(c if c.isprintable() else " " for c in raw[:limit*4]).split())[:limit]

def source_url(raw):
    if not isinstance(raw,str) or len(raw)>4096:
        return None
    try:
        if raw.startswith("//"):
            raw="https:"+raw
        t=target(raw,"standard")
        if t.literal or t.onion:
            return None
        p=urlsplit(t.url)
        fields=parse_qsl(p.query,keep_blank_values=True,max_num_fields=100)
        fields=[(k,v) for k,v in fields if not k.lower().startswith("utm_") and k.lower() not in TRACKING]
        return urlunsplit((p.scheme,p.netloc,p.path,urlencode(fields),""))
    except (ValueError,TypeError,FetchError):
        return None

def result_row(provider,kind,rank,raw,title,description=""):
    url=source_url(raw)
    if not url:
        return None
    return {"provider":provider,"match_type":kind,"provider_rank":rank,
            "source_url":url,"title":clean_text(title),
            "description":clean_text(description,500),"identity_verified":False}

def dict_at(obj,*keys):
    for k in keys:
        if not isinstance(obj,dict):
            return None
        obj=obj.get(k)
    return obj

def rows_at(obj,*keys):
    r=dict_at(obj,*keys)
    return r if isinstance(r,list) else None

class StateParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.states=[]
        self.title_parts=[]
        self.in_title=False
        self.challenge=False
        self.login=False
        self.consent=False
        self.state_attributes=0
        self.state_parse_errors=0
        self.state_without_initial=0
        self.scripts=0
        self.forms=0
        self.images_app_roots=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="script":
            self.scripts+=1
        if tag=="form":
            self.forms+=1
        if isinstance(a.get("id"),str) and a["id"].startswith("ImagesApp-"):
            self.images_app_roots+=1
        if tag=="title":
            self.in_title=True
        if tag in ("form","iframe"):
            loc=(a.get("action") or a.get("src") or "").lower()
            if "captcha" in loc or "showcaptcha" in loc or "/sorry/" in loc:
                self.challenge=True
            if "/login" in loc or "passport.yandex" in loc or "login.live.com" in loc:
                self.login=True
            if "/consent" in loc or "consent." in loc:
                self.consent=True
        if "data-state" in a:
            self.state_attributes+=1
        if "data-state" in a and self.state_attributes<=16 and len(self.states)<8:
            value=a["data-state"]
            if isinstance(value,str) and len(value)<=MAX_HTML:
                try:
                    state=json.loads(value)
                    if isinstance(state,dict) and isinstance(state.get("initialState"),dict):
                        self.states.append(state["initialState"])
                    else:
                        self.state_without_initial+=1
                except (ValueError,RecursionError):
                    self.state_parse_errors+=1
    def handle_endtag(self,tag):
        if tag=="title":
            self.in_title=False
    def handle_data(self,data):
        if self.in_title and len(self.title_parts)<8:
            self.title_parts.append(data[:300])

def schema_summary(parser,body_bytes):
    info={"body_bytes":body_bytes,"state_attributes":parser.state_attributes,"state_objects":len(parser.states),
          "state_parse_errors":parser.state_parse_errors,"state_without_initial":parser.state_without_initial,
          "scripts":parser.scripts,"forms":parser.forms,"images_app_roots":parser.images_app_roots,
          "challenge":parser.challenge,"login":parser.login,"consent":parser.consent}
    sections={}
    for state in parser.states:
        preview=state.get("cbirPreview")
        if isinstance(preview,dict):
            info["preview_present"]=True
            if preview.get("imageExpired") is True:
                info["preview_expired"]=True
            if preview.get("imageWidth")==0:
                info["preview_zero_width"]=True
        for key,fields in SCHEMA_SECTIONS.items():
            obj=state.get(key)
            if not isinstance(obj,dict):
                continue
            dst=sections.setdefault(key,{})
            for field in fields:
                if field not in obj:
                    continue
                value=obj[field]
                if isinstance(value,list):
                    d={"kind":"list","count":min(len(value),100000),"row_fields":[k for k in SCHEMA_ROW_KEYS if any(isinstance(row,dict) and k in row for row in value[:5])]}
                elif isinstance(value,dict):
                    d={"kind":"object"}
                else:
                    d={"kind":"scalar"}
                dst[field]=d
    info["sections"]=sections
    return info

def safe_schema(info):
    if not isinstance(info,dict):
        return {}
    out={k:info[k] for k in SCHEMA_COUNTS if type(info.get(k)) is int and 0<=info[k]<=MAX_HTML}
    out.update({k:info[k] for k in SCHEMA_FLAGS if type(info.get(k)) is bool})
    sections=info.get("sections")
    if isinstance(sections,dict):
        out["sections"]={}
        for key,fields in SCHEMA_SECTIONS.items():
            obj=sections.get(key)
            if not isinstance(obj,dict):
                continue
            dst={}
            for field in fields:
                d=obj.get(field)
                if not isinstance(d,dict) or d.get("kind") not in ("list","object","scalar"):
                    continue
                row={"kind":d["kind"]}
                if type(d.get("count")) is int and 0<=d["count"]<=100000:
                    row["count"]=d["count"]
                if isinstance(d.get("row_fields"),list):
                    row["row_fields"]=[k for k in SCHEMA_ROW_KEYS if k in d["row_fields"]]
                dst[field]=row
            out["sections"][key]=dst
    return out

def page_state(body,diagnostic=None):
    if type(body) is not bytes or len(body)>MAX_HTML:
        raise FetchError("visual_body_budget")
    parser=StateParser()
    parser.feed(body.decode("utf-8","replace"))
    title=" ".join(parser.title_parts).casefold()
    parser.challenge=parser.challenge or any(x in title for x in ("captcha","are you not a robot","verify you are human","unusual traffic","подтвердите, что вы не робот"))
    parser.login=parser.login or title in ("sign in","log in","login","вход")
    parser.consent=parser.consent or title in ("consent","before you continue","cookie consent")
    if diagnostic is not None:
        diagnostic.update(schema_summary(parser,len(body)))
    if parser.challenge:
        raise FetchError("provider_challenge")
    if parser.login:
        raise FetchError("provider_login_required")
    if parser.consent:
        raise FetchError("provider_consent_required")
    return parser.states

def yandex_results(body,mode,diagnostic=None):
    states=page_state(body,diagnostic)
    if not states:
        raise FetchError("visual_schema_changed")
    matches=[]
    section_seen=False
    malformed=0
    for state in states:
        preview=state.get("cbirPreview")
        if isinstance(preview,dict) and (preview.get("imageExpired") is True or preview.get("imageWidth")==0):
            raise FetchError("provider_image_unavailable")
        sections=[]
        if mode=="duplicate":
            sections=[("duplicate","cbirSites","sites"),("duplicate","cbirSitesList","sites")]
        elif mode=="visual_similarity":
            sections=[("visual_similarity","cbirSimilar","thumbs")]
        elif mode=="product":
            sections=[("product","cbirMarketProducts","products"),("visual_similarity","cbirSimilar","thumbs")]
        else:
            raise FetchError("invalid_visual_mode")
        for kind,k1,k2 in sections:
            values=rows_at(state,k1,k2)
            if values is None:
                continue
            section_seen=True
            for i,item in enumerate(values[:MAX_PER_SECTION],1):
                if not isinstance(item,dict):
                    malformed+=1
                    continue
                # Only page/merchant URLs, not thumb/image URLs, not provider
                # click trackers. Unknown layouts remain unverified.
                link=item.get("url") if kind=="duplicate" else (
                    item.get("pageUrl") or item.get("siteUrl") or item.get("hostPageUrl") or
                    dict_at(item,"source","url") or (item.get("url") if kind=="product" else None))
                name=item.get("title") or item.get("name") or dict_at(item,"source","title")
                r=result_row("yandex_cbir",kind,i,link,name,item.get("description",""))
                if r:
                    matches.append(r)
                else:
                    malformed+=1
    if not section_seen:
        raise FetchError("visual_schema_changed")
    if not matches and malformed:
        raise FetchError("visual_schema_changed")
    return {"status":"ok" if matches else "no_results","provider":"yandex_cbir",
            "matches":matches,"unparsed_items":malformed}

def bing_results(payload,mode):
    if not isinstance(payload,dict) or not isinstance(payload.get("tags"),list):
        raise FetchError("visual_schema_changed")
    allowed={"duplicate":{"PagesIncluding":"duplicate"},
             "visual_similarity":{"VisualSearch":"visual_similarity"},
             "product":{"VisualSearch":"visual_similarity","SimilarProducts":"product","ProductVisualSearch":"product"}}.get(mode)
    if allowed is None:
        raise FetchError("invalid_visual_mode")
    matches=[]
    seen=False
    malformed=0
    for tag in payload["tags"][:20]:
        if not isinstance(tag,dict) or not isinstance(tag.get("actions"),list):
            continue
        for action in tag["actions"][:40]:
            if not isinstance(action,dict):
                continue
            kind=allowed.get(action.get("actionType")) if isinstance(action.get("actionType"),str) else None
            if not kind:
                continue
            values=rows_at(action,"data","value")
            if values is None:
                continue
            seen=True
            for i,item in enumerate(values[:MAX_PER_SECTION],1):
                if not isinstance(item,dict):
                    malformed+=1
                    continue
                r=result_row("bing_visual",kind,i,item.get("hostPageUrl") or (item.get("url") if kind=="product" else None),
                             item.get("name") or item.get("title"),item.get("description",""))
                if r:
                    matches.append(r)
                else:
                    malformed+=1
    if not seen or (not matches and malformed):
        raise FetchError("visual_schema_changed")
    return {"status":"ok" if matches else "no_results","provider":"bing_visual","matches":matches,"unparsed_items":malformed}

def merge_visual(results,mode,hint="",max_results=10):
    """Reciprocal-rank fusion, explicit product vs similar semantics. No LLM."""
    if mode not in MODES or type(max_results) is not int or not 1<=max_results<=20 or not isinstance(hint,str) or len(hint)>500:
        raise ValueError("visual_limits")
    if not isinstance(results,list) or len(results)>3:
        raise ValueError("visual_limits")
    query=set(tokens(hint))
    candidates={}
    statuses=[]
    for result in results:
        provider=result.get("provider")
        if provider not in (*PROVIDERS,"tineye_searxng"):
            raise ValueError("visual_provider")
        status_row={k:result[k] for k in ("provider","status","error","http_status","unparsed_items") if k in result}
        trace=result.get("http_trace")
        if isinstance(trace,list):
            events=[]
            for e in trace[:4]:
                if not isinstance(e,dict) or e.get("method") not in ("GET","POST") or type(e.get("http_status")) is not int:
                    continue
                event={"method":e["method"],"http_status":e["http_status"]}
                headers=e.get("duplicate_headers")
                if isinstance(headers,list):
                    event["duplicate_headers"]=[h for h in ("content-type","content-length","transfer-encoding","content-encoding","location") if h in headers]
                if e.get("redirect_origin") in ("same_origin","other_origin","missing","invalid"):
                    event["redirect_origin"]=e["redirect_origin"]
                if e.get("redirect_path") in ("challenge","login","consent","images_search","images_detail_search","knowledge","text_search","root","other","missing","invalid","ambiguous_location"):
                    event["redirect_path"]=e["redirect_path"]
                if isinstance(e.get("page_schema"),dict):
                    event["page_schema"]=safe_schema(e["page_schema"])
                if e.get("search_redirect_kind") in ("visual_search_text","text_query","no_query","invalid_query"):
                    event["search_redirect_kind"]=e["search_redirect_kind"]
                if isinstance(e.get("content_types"),list):
                    event["content_types"]=[x if x in ("text/html","application/xhtml+xml","application/json","text/plain","application/octet-stream") else "other" for x in e["content_types"][:8]]
                if e.get("content_type_normalized") is True:
                    event["content_type_normalized"]=True
                shape=e.get("redirect_route_shape")
                if isinstance(shape,str) and shape.startswith("/") and len(shape)<=160:
                    safe=("images","image","detail","detailv2","search","visualsearch","async","api","custom","knowledge","fd","auth","redirect","turing","captcha","challenge","sorry","login","signin","consent","privacy","cookie","cookieconsent","account","accounts","verify","verification","error","blocked","unsupported","region","country","locale","market","home","index","index.html","default","default.aspx","sbi","sbiupload","searchbyimage","[redacted]")
                    event["redirect_route_shape"]="/"+"/".join(x if x in safe else "[redacted]" for x in shape.split("/")[1:9])
                events.append(event)
            status_row["http_trace"]=events
        statuses.append(status_row)
        for row in result.get("matches",[])[:120]:
            if not isinstance(row,dict) or row.get("provider")!=provider:
                continue
            kind=row.get("match_type")
            if kind not in MODES or (mode!="product" and kind!=mode) or (mode=="product" and kind=="duplicate"):
                continue
            url=source_url(row.get("source_url"))
            rank=row.get("provider_rank")
            if not url or type(rank) is not int or not 1<=rank<=60:
                continue
            obj=candidates.setdefault(url,{"source_url":url,"title":"","description":"","evidence":{},"match_type":kind,
                                           "identity_verified":False})
            title=clean_text(row.get("title"))
            if len(title)>len(obj["title"]):
                obj["title"]=title
            description=clean_text(row.get("description"),500)
            if len(description)>len(obj["description"]):
                obj["description"]=description
            if kind=="product":
                obj["match_type"]="product"
            prev=obj["evidence"].get(provider)
            if prev is None or rank<prev["rank"]:
                obj["evidence"][provider]={"rank":rank,"match_type":kind}
    for obj in candidates.values():
        hits=query&set(tokens(obj["title"]+" "+obj["description"]))
        obj["rank_score"]=round(sum(1/(20+x["rank"]) for x in obj["evidence"].values())+
                                (0.025 if obj["match_type"]=="product" else 0)+0.02*len(hits)/max(1,len(query)),6)
        obj["evidence"]=[{"provider":p,**e} for p,e in sorted(obj["evidence"].items())]
    ranked=sorted(candidates.values(),key=lambda x:(-x["rank_score"],x["source_url"]))[:max_results]
    failed=any(x.get("status") not in ("ok","no_results") for x in statuses)
    status=("partial" if failed else "ok") if ranked else ("unavailable" if failed or not statuses else "no_results")
    return {"status":status,"mode":mode,"matches":ranked,"providers":statuses,
            "identity_verified":False,"score_semantics":"rank_heuristic_not_probability"}

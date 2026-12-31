"""Deterministic text/Markdown extraction. No network calls from this module."""
import json
import re
from urllib.parse import urljoin,urlsplit
from .fetch_policy import FetchError,target

MODES=("auto","article","documentation","full","rendered")
DEFAULT_CHARS=16000
MAX_CHARS=160000
MAX_ASSETS=16
# Causes, not statuses. A challenge gate can be passed by executing the page;
# a session state cannot, so a browser there only repeats the same answer.
AUTH_MARKERS=("you signed in with another tab or window","access denied","sign in to continue")
CHALLENGE_MARKERS=("verify you are human","just a moment","checking your browser","captcha")

def decode(body,content_type):
    m=re.search(r"charset\s*=\s*['\"]?([a-zA-Z0-9._-]{1,40})",content_type,re.I)
    if m:
        try:
            return body.decode(m[1],errors="replace")
        except LookupError:
            pass
    return body.decode("utf-8",errors="replace")

def clean_inline(text):
    return re.sub(r"\s+"," ",text).strip()

def escape_inline(s):
    return re.sub(r"([\\\[\]<>*_])",r"\\\1",s)

def safe_link(raw,base,profile):
    try:
        return target(urljoin(base,raw),profile).url
    except (FetchError,ValueError,TypeError):
        return None

def document_metadata(soup,url,profile):
    """Collect references only. Never fetch images, execute scripts, or trust
    a publisher canonical as proof of identity.
    """
    from .fetch_filters import blocked
    assets=[]
    seen=set()
    def add(raw,source,alt=""):
        if len(assets)>=MAX_ASSETS or not isinstance(raw,str) or not 1<=len(raw)<=2048 or not raw.strip():
            return
        ref=safe_link(raw.strip(),url,profile)
        if not ref or ref in seen or blocked(ref,"other"):
            return
        seen.add(ref)
        assets.append({"url":ref,"kind":"image","source":source,
                       "alt":clean_inline(alt)[:200] if isinstance(alt,str) else "",
                       "verified":False})
    def add_srcset(raw,source,alt=""):
        if not isinstance(raw,str) or len(raw)>12000 or "data:" in raw.lower():
            return
        for item in raw.split(",")[:8]:
            parts=item.strip().split()
            if parts and (len(parts)==1 or len(parts)==2 and re.fullmatch(r"[0-9]+(?:[.][0-9]+)?[wx]",parts[1])):
                add(parts[0],source,alt)
    canonical=None
    for node in soup.select("link[rel]")[:64]:
        rel=[str(x).lower() for x in node.get("rel",[])]
        if "canonical" in rel and canonical is None:
            canonical=safe_link(node.get("href",""),url,profile) if node.get("href") else None
        if "image_src" in rel:
            add(node.get("href"),"image_src")
    for node in soup.select("meta[property],meta[name]")[:128]:
        key=str(node.get("property",node.get("name",""))).lower()
        if key in ("og:image","og:image:url","og:image:secure_url","twitter:image","twitter:image:src"):
            add(node.get("content"),key.replace(":","_"))
    root=soup.select_one("main,article,[role=main]") or soup.body or soup
    nodes=root.select("img,picture source",limit=128)
    if len(nodes)<128:
        nodes+= (soup.body or soup).select("img,picture source",limit=128)
    for node in nodes:
        if node.find_parent(["nav","footer","aside","form"]):
            continue
        alt=node.get("alt","")
        for field in ("src","data-src","data-original"):
            add(node.get(field),"html_"+field,alt)
        for field in ("srcset","data-srcset"):
            add_srcset(node.get(field),"html_"+field,alt)
    return {"media_assets":assets,"canonical_url":canonical,
            "canonical_verified":False,"canonical_provenance":"publisher_link" if canonical else None}

def code_fence(text):
    runs=re.findall(r"\x60+",text)
    fence="\x60"*max(3,1+max(map(len,runs),default=0))
    return fence+"\n"+text.rstrip()+"\n"+fence

def markdown_dom(soup,base,profile,full=False):
    from bs4 import NavigableString,Tag
    for node in soup.select("script,style,noscript,template,svg,iframe,canvas,form,button,nav,footer,aside,[role=navigation],[role=banner],[role=contentinfo],.advertisement,.cookie-banner,.cookie-consent,[hidden]"):
        node.decompose()
    root=(soup.body or soup) if full else (soup.select_one("main,article,[role=main]") or soup.body or soup)
    def render(n):
        if isinstance(n,NavigableString):
            return escape_inline(re.sub(r"\s+"," ",str(n)))
        if not isinstance(n,Tag) or not n.name:
            return ""
        tag=n.name.lower()
        if tag=="pre":
            return "\n\n"+code_fence(n.get_text())+"\n\n"
        if tag=="code":
            val=n.get_text()
            fence="\x60"*max(1,1+max(map(len,re.findall(r"\x60+",val)),default=0))
            return fence+val+fence
        if tag=="table":
            lines=[]
            for row in n.find_all("tr"):
                cells=[clean_inline(c.get_text(" ",strip=True)).replace("|",r"\|") for c in row.find_all(["td","th"],recursive=False)]
                if cells:
                    lines.append(cells)
            if not lines:
                return ""
            width=min(16,max(map(len,lines)))
            def line(c):
                return "| "+" | ".join((c+[""]*width)[:width])+" |"
            return "\n\n"+line(lines[0])+"\n"+line(["---"]*width)+"\n"+"\n".join(line(c) for c in lines[1:100])+"\n\n"
        if tag=="img":
            alt=clean_inline(n.get("alt",""))
            return escape_inline(alt) if alt else ""
        if tag=="br":
            return "\n"
        inner="".join(render(c) for c in n.children)
        if tag=="a":
            href=safe_link(n.get("href",""),base,profile) if n.get("href") else None
            return "["+inner.strip()+"]("+href.replace("(","%28").replace(")","%29")+")" if href and inner.strip() else inner
        if re.fullmatch(r"h[1-6]",tag):
            return "\n\n"+"#"*int(tag[1])+" "+inner.strip()+"\n\n"
        if tag=="li":
            return "\n- "+inner.strip()+"\n"
        if tag in ("p","div","section","article","main","ul","ol","blockquote","dl","dt","dd","hr"):
            return "\n\n"+inner.strip()+"\n\n"
        return inner
    md=render(root)
    return re.sub(r"\n{3,}","\n\n",md).strip()

def bounded(text,limit):
    if len(text)<=limit:
        return text,False
    cut=text[:limit]
    point=cut.rfind("\n")
    if point>=int(limit*.8):
        cut=cut[:point]
    return cut.rstrip(),True

def extract(body,content_type,url,profile,mode="auto",max_chars=DEFAULT_CHARS):
    if mode not in MODES or type(max_chars) is not int or not 1000<=max_chars<=MAX_CHARS:
        raise FetchError("invalid_extraction_mode")
    mime=content_type.split(";",1)[0].strip().lower()
    raw=decode(body,content_type)
    title=""
    warnings=[]
    metadata={}
    interstitial=False
    challenge_gate=False
    if mime in ("text/html","application/xhtml+xml",""):
        from bs4 import BeautifulSoup
        soup=BeautifulSoup(raw,"lxml")
        title=clean_inline(soup.title.get_text())[:300] if soup.title else ""
        metadata=document_metadata(soup,url,profile)
        scripts=bool(soup.find("script"))
        app_root=bool(soup.select_one("#root,#__next,#app,[data-reactroot]"))
        doc=markdown_dom(soup,url,profile,full=mode=="full")
        if mode in ("documentation","full"):
            md=doc
            method="dom_markdown"
        else:
            import trafilatura
            # Explicitly extraction only; never trafilatura.fetch_url or its downloader.
            try:
                article=trafilatura.extract(raw,url=url,output_format="markdown",
                    include_links=True,include_tables=True,include_comments=False,
                    favor_precision=True) or ""
            except Exception:
                article=""
                warnings.append("article_extractor_failed")
            # Documentation-like pages retain code and tables via DOM extraction.
            structured=bool(soup.find("pre") or soup.find("table") or len(soup.select("main h1,main h2,main h3,article h1,article h2,article h3"))>=2)
            if mode=="article" and article:
                md=article
                method="trafilatura"
            elif structured or len(article.strip())<150:
                md=doc
                method="dom_markdown"
            else:
                md=article
                method="trafilatura"
        visible=clean_inline(soup.get_text(" ",strip=True))
        useful=len(clean_inline(md))
        # Distinguish access interstitials (not a browser bypass target)
        # from a small JavaScript application shell.
        lowered=(title+" "+visible).casefold()
        interstitial=useful<1200 and any(x in lowered for x in (AUTH_MARKERS+CHALLENGE_MARKERS))
        challenge_gate=interstitial and any(x in lowered for x in CHALLENGE_MARKERS)
        placeholder=any(x in lowered for x in ("loading","enable javascript","please wait"))
        dynamic=not interstitial and (useful<220 and len(visible)<500 or
                     useful<1000 and scripts and (app_root or placeholder))
        if interstitial:
            warnings.append("access_interstitial")
            if challenge_gate:
                warnings.append("challenge_gate")
    elif mime=="application/json" or mime.endswith("+json"):
        try:
            md=json.dumps(json.loads(raw),ensure_ascii=False,indent=2)
        except (ValueError,RecursionError):
            raise FetchError("invalid_json_document") from None
        method="json"
        dynamic=False
    elif mime.startswith("text/") or mime in ("application/xml","application/javascript"):
        md=raw.strip()
        method="plain_text"
        dynamic=False
    else:
        raise FetchError("unsupported_content_type")
    md,truncated=bounded(md,max_chars)
    return {"title":title,"markdown":md,"method":method,"truncated":truncated,
            "dynamic_candidate":dynamic,"interstitial":interstitial,
            "challenge_gate":challenge_gate,"warnings":warnings,**metadata}

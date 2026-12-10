"""Experimental IQDB artwork lookup. No account, redirects or challenge bypass.
Parse only explicit result tables and known artwork page URLs. Never return
uploaded-image URLs, thumbnails, third-party search links or raw HTML.
"""
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit
from tethys_search.fetch_policy import FetchError
from .visual_normalize import source_url,MAX_HTML,result_row

ENDPOINT="https://iqdb.org/"
HOSTS={
    "danbooru.donmai.us":r"/posts/[0-9]+",
    "gelbooru.com":r"/index.php",
    "www.gelbooru.com":r"/index.php",
    "yande.re":r"/post/show/[0-9]+(?:/[^/?#]*)?",
    "konachan.com":r"/post/show/[0-9]+(?:/[^/?#]*)?",
    "konachan.net":r"/post/show/[0-9]+(?:/[^/?#]*)?",
    "www.zerochan.net":r"/[0-9]+",
    "zerochan.net":r"/[0-9]+",
    "anime-pictures.net":r"/pictures/view_post/[0-9]+(?:/[^/?#]*)?",
    "e-shuushuu.net":r"/image/[0-9]+/?",
}
def artwork_url(value):
    url=source_url(value)
    if not url:
        return None
    p=urlsplit(url)
    pattern=HOSTS.get(p.hostname)
    if not pattern or not re.fullmatch(pattern,p.path):
        return None
    if "gelbooru.com" in p.hostname:
        from urllib.parse import parse_qs
        try:
            q=parse_qs(p.query,max_num_fields=12)
        except ValueError:
            return None
        if q.get("page")!=["post"] or q.get("s")!=["view"] or len(q.get("id",[]))!=1 or not q["id"][0].isdigit():
            return None
    return url

class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.tables=[]
        self.active=None
        self.saw_pages=False
        self.challenge=False
        self.in_title=False
        self.title=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("input","img","br","hr","meta","link","area","source","wbr"):
            return
        if tag=="title":
            self.in_title=True
        if tag=="form" and "captcha" in str(a.get("action","")).casefold():
            self.challenge=True
        if len(self.stack)>=80:
            raise FetchError("visual_schema_changed")
        parent=bool(self.stack and self.stack[-1][1])
        inside=parent or a.get("id") in ("pages","more1")
        self.saw_pages|=inside
        self.stack.append((tag,inside))
        if tag=="table" and inside and self.active is None and len(self.tables)<40:
            self.active={"links":[],"text":[]}
        if tag=="a" and self.active is not None:
            v=a.get("href")
            if isinstance(v,str) and len(v)<=4096 and len(self.active["links"])<12:
                self.active["links"].append(v)
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in ("input","img","br","hr","meta","link","area","source","wbr"):
            self.handle_endtag(tag)
    def handle_endtag(self,tag):
        if tag=="title":
            self.in_title=False
        if tag=="table" and self.active is not None:
            self.tables.append(self.active)
            self.active=None
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:
                del self.stack[i:]
                break
    def handle_data(self,data):
        if self.in_title and len(self.title)<8:
            self.title.append(data[:300])
        if self.active is not None and len(self.active["text"])<80:
            self.active["text"].append(data[:500])

def parse_iqdb(body):
    if type(body) is not bytes or len(body)>MAX_HTML:
        raise FetchError("visual_body_budget")
    parser=Tables()
    parser.feed(body.decode("utf-8","replace"))
    title=" ".join(parser.title).casefold()
    if parser.challenge or any(x in title for x in ("captcha","verify","just a moment","access denied")):
        raise FetchError("provider_challenge")
    if not parser.saw_pages or not parser.tables:
        raise FetchError("visual_schema_changed")
    matches=[]
    seen=set()
    no_match=False
    for table in parser.tables:
        text=" ".join(" ".join(table["text"]).split())
        if "no relevant matches" in text.casefold():
            no_match=True
            continue
        scores=re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*%\s*similarity\b",text,re.I)
        if len(scores)!=1 or not 0<=float(scores[0])<=100:
            continue
        score=float(scores[0])
        for raw in table["links"]:
            url=artwork_url(raw)
            if not url or url in seen:
                continue
            seen.add(url)
            r=result_row("iqdb","visual_similarity",len(matches)+1,url,
                         "IQDB artwork reference",f"Provider-reported similarity: {score:g}%")
            if r:
                r["provider_similarity_percent"]=score
                matches.append(r)
            if len(matches)>=20:
                break
        if len(matches)>=20:
            break
    if not matches and not no_match:
        raise FetchError("visual_schema_changed")
    return {"status":"ok" if matches else "no_results","provider":"iqdb","matches":matches,"http_status":200}

def iqdb(transport,data,mode,trace):
    if mode!="visual_similarity":
        raise FetchError("invalid_visual_mode")
    from .visual_transport import exchange,multipart
    body,mime=multipart([("file",data,"image.jpg","image/jpeg")])
    status,loc,typ,raw=exchange(transport,ENDPOINT,"POST",body,mime,trace)
    if status!=200:
        raise FetchError("provider_redirect_blocked")
    if typ not in ("text/html","application/xhtml+xml"):
        raise FetchError("provider_content_type")
    return parse_iqdb(raw)

"""Scoped accountless web endpoints, through C005 pinned transport.
No auth/signature synthesis, cookie persistence, automatic cross-origin navigation,
browser stealth, retries, or challenge handling. Only explicit provider request.
"""
import base64
import hashlib
import http.client
import json
import re
import secrets
from urllib.parse import urlencode,urlsplit,urljoin,parse_qs
from tethys_search.fetch_policy import FetchError,target
from tethys_search.fetch_filters import blocked
from .visual_normalize import yandex_results,bing_results,page_state,MODES,MAX_HTML

YANDEX="https://yandex.com/images/search"
BING="https://www.bing.com/images/search"
KNOWLEDGE="https://www.bing.com/images/api/custom/knowledge"
MAX_IMAGE=4*1024*1024

def multipart(fields):
    boundary="tethys-"+secrets.token_hex(24)
    parts=[]
    for name,value,filename,mime in fields:
        if boundary.encode() in value:
            raise FetchError("multipart_boundary")
        header=f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
        if filename:
            header+=f'; filename="{filename}"'
        if mime:
            header+="\r\nContent-Type: "+mime
        parts.extend((header.encode()+b"\r\n\r\n",value,b"\r\n"))
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts),"multipart/form-data; boundary="+boundary

def exchange(transport,url,method,body=None,mime=None):
    """One bounded HTTPS transaction. Caller controls all follow-up paths."""
    if transport.profile!="standard":
        raise FetchError("provider_not_admitted")
    t=target(url,"standard",transport.extra)
    if t.scheme!="https" or (t.host,t.path.split("?",1)[0]) not in (
            ("yandex.com","/images/search"),("www.bing.com","/images/search"),
            ("www.bing.com","/images/api/custom/knowledge")):
        raise FetchError("visual_endpoint_blocked")
    if method not in ("GET","POST") or (method=="GET" and body is not None) or (method=="POST" and not isinstance(body,bytes)):
        raise FetchError("method_blocked")
    why=blocked(t.url,domains=transport.domains)
    if why:
        raise FetchError(why)
    transport.budget.request()
    if body:
        transport.budget.add(len(body))
    sock=transport.connect(t)
    conn=http.client.HTTPConnection(t.host,t.port,timeout=transport.budget.remaining())
    conn.sock=sock
    conn.auto_open=0
    response=None
    try:
        headers={"Host":t.host,"Accept":"text/html, application/json","Accept-Encoding":"identity",
                 "Connection":"close","User-Agent":"TethysSearch/1.0"}
        if mime:
            headers["Content-Type"]=mime
        conn.request(method,t.path,body=body,headers=headers)
        response=http.client.HTTPResponse(sock,method=method)
        response.begin()
        if sum(len(k)+len(v) for k,v in response.getheaders())>65536:
            raise FetchError("header_budget")
        for key in ("Content-Type","Content-Length","Transfer-Encoding","Content-Encoding","Location"):
            if len(response.headers.get_all(key,[]))>1:
                raise FetchError("ambiguous_header")
        status=response.status
        if status in (301,302,303,307,308):
            return status,response.getheader("Location",""),"",""
        if status==429:
            raise FetchError("provider_rate_limited")
        if status in (401,403):
            raise FetchError("provider_blocked")
        if status!=200:
            raise FetchError("provider_http")
        if response.getheader("Content-Encoding","identity").strip().lower() not in ("","identity"):
            raise FetchError("unsupported_content_encoding")
        length=response.getheader("Content-Length")
        transfer=response.getheader("Transfer-Encoding","").strip().lower()
        if transfer not in ("","chunked") or (transfer and length is not None):
            raise FetchError("ambiguous_framing")
        if length is not None and (not length.isdecimal() or int(length)>MAX_HTML):
            raise FetchError("visual_body_budget")
        typ=response.getheader("Content-Type","").split(";",1)[0].strip().lower()
        if typ not in ("text/html","application/json","application/xhtml+xml"):
            raise FetchError("provider_content_type")
        buf=bytearray()
        while True:
            sock.settimeout(transport.budget.remaining())
            part=response.read1(65536)
            if not part:
                break
            buf.extend(part)
            transport.budget.add(len(part))
            if len(buf)>MAX_HTML:
                raise FetchError("visual_body_budget")
        if length is not None and len(buf)!=int(length):
            raise FetchError("incomplete_body")
        return status,"",typ,bytes(buf)
    finally:
        if response is not None:
            response.close()
        conn.close()

def validate_result_location(base,location,host):
    if not isinstance(location,str) or not 1<=len(location)<=4096:
        raise FetchError("provider_redirect_blocked")
    t=target(urljoin(base,location),"standard")
    p=urlsplit(t.url)
    if t.host!=host or t.scheme!="https" or p.path!="/images/search":
        # Explicit CAPTCHA/login paths are distinguished without visiting them.
        low=location.casefold()
        if "captcha" in low or "/sorry/" in low:
            raise FetchError("provider_challenge")
        if "login" in low or "passport" in low:
            raise FetchError("provider_login_required")
        raise FetchError("provider_redirect_blocked")
    return t.url

def yandex(transport,data,mode):
    # Request the overview for product: includes market and similar sections.
    params={"rpt":"imageview"}
    if mode=="duplicate":
        params["cbir_page"]="sites"
    elif mode=="visual_similarity":
        params["cbir_page"]="similar"
    url=YANDEX+"?"+urlencode(params)
    body,mime=multipart([("prg",b"1",None,None),("upfile",data,"image.jpg","image/jpeg")])
    status,loc,typ,raw=exchange(transport,url,"POST",body,mime)
    if status in (302,303):
        nxt=validate_result_location(url,loc,"yandex.com")
        # No repeated upload, one narrowly scoped GET, no arbitrary redirects.
        status,loc,typ,raw=exchange(transport,nxt,"GET")
    if status!=200:
        raise FetchError("provider_redirect_blocked")
    if typ not in ("text/html","application/xhtml+xml"):
        raise FetchError("provider_content_type")
    return yandex_results(raw,mode)|{"http_status":200}

def bing(transport,data,mode):
    url=BING+"?view=detailv2&iss=sbiupload"
    body,mime=multipart([("cbir",b"sbi",None,None),("imageBin",base64.b64encode(data),None,None)])
    status,loc,typ,raw=exchange(transport,url,"POST",body,mime)
    token=None
    if status in (302,303):
        nxt=validate_result_location(url,loc,"www.bing.com")
        params=parse_qs(urlsplit(nxt).query,max_num_fields=40)
        values=params.get("insightsToken",[])
        token=values[0] if len(values)==1 else None
        status,loc,typ,raw=exchange(transport,nxt,"GET")
    if status!=200:
        raise FetchError("provider_redirect_blocked")
    if typ not in ("text/html","application/xhtml+xml"):
        raise FetchError("provider_content_type")
    page_state(raw) # challenge/login classification; no DOM code execution
    text=raw.decode("utf-8","replace")
    # Do not decrypt or synthesize signatures, and never impersonate a
    # logged-in/verified session. Report the requirement instead.
    if "imageSignature" in text:
        raise FetchError("provider_signature_required")
    if not token:
        m=re.search(r"\bbcid_[A-Za-z0-9._-]{8,512}\b",text)
        token=m.group(0) if m else None
    if not isinstance(token,str) or not re.fullmatch(r"bcid_[A-Za-z0-9._-]{8,512}",token):
        raise FetchError("visual_schema_changed")
    info=json.dumps({"imageInfo":{"imageInsightsToken":token,"source":"Gallery"}},separators=(",",":")).encode()
    body,mime=multipart([("knowledgeRequest",info,None,"application/json")])
    url=KNOWLEDGE+"?"+urlencode({"insightsToken":token,"mkt":"en-us","safeSearch":"moderate",
                               "internalFeatures":"similarproducts","iss":"SBIUPLOADGET"})
    status,loc,typ,raw=exchange(transport,url,"POST",body,mime)
    if status!=200:
        raise FetchError("provider_redirect_blocked")
    if typ!="application/json":
        page_state(raw)
        raise FetchError("provider_content_type")
    return bing_results(json.loads(raw),mode)|{"http_status":200}

def visual_upload(row,transport):
    if not isinstance(row,dict) or set(row)!={"operation","provider","profile","consent","image_b64","sha256","mode"}:
        raise FetchError("invalid_request")
    provider=row["provider"]
    if provider not in ("bing_visual","yandex_cbir") or row["profile"]!="standard" or row["consent"] is not True:
        raise FetchError("provider_not_admitted")
    mode=row["mode"]
    if mode not in MODES:
        raise FetchError("invalid_visual_mode")
    raw=row["image_b64"]
    if not isinstance(raw,str) or len(raw)>4*((MAX_IMAGE+2)//3):
        raise FetchError("upload_budget")
    try:
        data=base64.b64decode(raw,validate=True)
    except ValueError:
        raise FetchError("invalid_base64") from None
    if not 4<=len(data)<=MAX_IMAGE or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise FetchError("sanitized_jpeg_required")
    if hashlib.sha256(data).hexdigest()!=row["sha256"]:
        raise FetchError("image_digest_mismatch")
    result=(yandex if provider=="yandex_cbir" else bing)(transport,data,mode)
    # Limit pipe output; merge worker retains only normalized candidates.
    result["matches"]=result["matches"][:60]
    return result

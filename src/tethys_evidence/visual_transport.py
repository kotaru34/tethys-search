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
MAX_RESULT_GETS=2
CRITICAL_HEADERS=("Content-Type","Content-Length","Transfer-Encoding","Content-Encoding","Location")

MEDIA_TYPES=("text/html","application/xhtml+xml","application/json")
UTF8_TYPE=re.compile(r'^[ \t]*(text/html|application/xhtml\+xml|application/json)[ \t]*(?:;[ \t]*charset[ \t]*=[ \t]*(?:utf-8|"utf-8"|utf8|"utf8")[ \t]*)?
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

def redirect_metadata(base,location):
    # Fixed categories only. Never return the raw Location, query values,
    # session identifiers, cookies, or arbitrary paths from the provider.
    if not isinstance(location,str) or not location:
        return {"redirect_origin":"missing","redirect_path":"missing"}
    try:
        p=urlsplit(urljoin(base,location))
        origin=urlsplit(base)
        host=p.hostname
        same=(p.scheme=="https" and host==origin.hostname and p.port in (None,443)
              and p.username is None and p.password is None)
        scope="same_origin" if same else "other_origin"
        path=p.path.casefold()
        if "captcha" in path or "/sorry/" in path or "captcha" in (host or ""):
            route="challenge"
        elif "login" in path or "signin" in path or "passport" in (host or "") or host=="login.live.com":
            route="login"
        elif "consent" in path or "consent" in (host or ""):
            route="consent"
        elif p.path=="/images/search":
            route="images_search"
        elif p.path=="/images/detail/search":
            route="images_detail_search"
        elif p.path=="/images/api/custom/knowledge":
            route="knowledge"
        elif p.path=="/":
            route="root"
        else:
            route="other"
        result={"redirect_origin":scope,"redirect_path":route}
        # Never disclose opaque path segments, query strings or fragments.
        if same and route=="other":
            parts=p.path.casefold().split("/")[1:9]
            result["redirect_route_shape"]="/"+"/".join(x if x in SAFE_ROUTE_SEGMENTS else "[redacted]" for x in parts)
        return result
    except (ValueError,TypeError):
        return {"redirect_origin":"invalid","redirect_path":"invalid"}

def exchange(transport,url,method,body=None,mime=None,trace=None):
    """One bounded HTTPS transaction. Caller controls all follow-up paths."""
    if transport.profile!="standard":
        raise FetchError("provider_not_admitted")
    t=target(url,"standard",transport.extra)
    path=t.path.split("?",1)[0]
    allowed=(t.host,path) in (("yandex.com","/images/search"),("www.bing.com","/images/search"),
                              ("www.bing.com","/images/api/custom/knowledge"))
    if t.host=="www.bing.com" and path=="/images/detail/search" and method=="GET":
        allowed=True
    if t.scheme!="https" or not allowed:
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
        status=response.status
        duplicates=[key.lower() for key in CRITICAL_HEADERS if len(response.headers.get_all(key,[]))>1]
        event={"method":method,"http_status":status,"duplicate_headers":duplicates}
        if trace is not None:
            trace.append(event)
        if status in (301,302,303,307,308):
            # Do not parse/read the redirect body. Only Location matters for
            # this transaction; duplicate framing headers are not consumed.
            # Conflicting OR repeated Location stays fail-closed.
            locations=response.headers.get_all("Location",[])
            if len(locations)>1:
                event["redirect_path"]="ambiguous_location"
                raise FetchError("ambiguous_header")
            location=locations[0] if locations else ""
            event.update(redirect_metadata(t.url,location))
            return status,location,"","" 
        if status==429:
            raise FetchError("provider_rate_limited")
        if status in (401,403):
            raise FetchError("provider_blocked")
        if status!=200:
            raise FetchError("provider_http")
        typ=body_content_type(response.headers.get_all("Content-Type",[]),duplicates,event)
        if response.getheader("Content-Encoding","identity").strip().lower() not in ("","identity"):
            raise FetchError("unsupported_content_encoding")
        length=response.getheader("Content-Length")
        transfer=response.getheader("Transfer-Encoding","").strip().lower()
        if transfer not in ("","chunked") or (transfer and length is not None):
            raise FetchError("ambiguous_framing")
        if length is not None and (not length.isdecimal() or int(length)>MAX_HTML):
            raise FetchError("visual_body_budget")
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
    meta=redirect_metadata(base,location)
    if meta["redirect_path"]=="challenge":
        raise FetchError("provider_challenge")
    if meta["redirect_path"]=="login":
        raise FetchError("provider_login_required")
    if meta["redirect_path"]=="consent":
        raise FetchError("provider_consent_required")
    paths=BING_RESULT_PATHS if host=="www.bing.com" else ("/images/search",)
    routes=("images_search","images_detail_search") if host=="www.bing.com" else ("images_search",)
    if meta["redirect_origin"]!="same_origin" or meta["redirect_path"] not in routes:
        raise FetchError("provider_redirect_blocked")
    t=target(urljoin(base,location),"standard")
    if t.host!=host or t.scheme!="https" or urlsplit(t.url).path not in paths:
        raise FetchError("provider_redirect_blocked")
    return t.url

def result_page(transport,url,host,body,mime,trace):
    status,loc,typ,raw=exchange(transport,url,"POST",body,mime,trace)
    visited={url}
    gets=0
    # 301/302/303 may transition from POST to GET. Never resend pixels.
    # No 307/308, cross-origin or unrelated path; stop on loops or limit.
    while status in (301,302,303):
        nxt=validate_result_location(url,loc,host)
        if nxt in visited:
            raise FetchError("provider_redirect_loop")
        if gets>=MAX_RESULT_GETS:
            raise FetchError("provider_redirect_budget")
        visited.add(nxt)
        gets+=1
        url=nxt
        status,loc,typ,raw=exchange(transport,url,"GET",trace=trace)
    if status!=200:
        raise FetchError("provider_redirect_blocked")
    return url,typ,raw

def yandex(transport,data,mode,trace):
    # Request the overview for product: includes market and similar sections.
    params={"rpt":"imageview"}
    if mode=="duplicate":
        params["cbir_page"]="sites"
    elif mode=="visual_similarity":
        params["cbir_page"]="similar"
    url=YANDEX+"?"+urlencode(params)
    body,mime=multipart([("prg",b"1",None,None),("upfile",data,"image.jpg","image/jpeg")])
    _,typ,raw=result_page(transport,url,"yandex.com",body,mime,trace)
    if typ not in ("text/html","application/xhtml+xml"):
        raise FetchError("provider_content_type")
    return yandex_results(raw,mode)|{"http_status":200}

def bing(transport,data,mode,trace):
    url=BING+"?view=detailv2&iss=sbiupload"
    body,mime=multipart([("cbir",b"sbi",None,None),("imageBin",base64.b64encode(data),None,None)])
    final,typ,raw=result_page(transport,url,"www.bing.com",body,mime,trace)
    params=parse_qs(urlsplit(final).query,max_num_fields=40)
    values=params.get("insightsToken",[])
    token=values[0] if len(values)==1 else None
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
    status,loc,typ,raw=exchange(transport,url,"POST",body,mime,trace)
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
    trace=[]
    try:
        result=(yandex if provider=="yandex_cbir" else bing)(transport,data,mode,trace)
    except FetchError as exc:
        exc.visual_trace=trace
        raise
    except (ValueError,TypeError,KeyError,RecursionError,OSError,http.client.HTTPException):
        exc=FetchError("provider_failed")
        exc.visual_trace=trace
        raise exc from None
    # Limit pipe output; merge worker retains only normalized candidates.
    result["matches"]=result["matches"][:60]
    result["http_trace"]=trace
    return result
,re.I|re.ASCII)
BING_RESULT_PATHS=("/images/search","/images/detail/search")
SAFE_ROUTE_SEGMENTS=frozenset(("images","image","detail","detailv2","search","visualsearch","async","api","custom","knowledge","fd","auth","redirect","turing","captcha","challenge","sorry","login","signin","consent","privacy","cookie","cookieconsent","account","accounts","verify","verification","error","blocked","unsupported","region","country","locale","market","home","index","index.html","default","default.aspx","sbi","sbiupload","searchbyimage"))

def body_content_type(values,duplicates,event):
    if any(h!="content-type" for h in duplicates):
        raise FetchError("ambiguous_header")
    if len(values)>1:
        kinds=[]
        for value in values[:8]:
            media=value.split(";",1)[0].strip().lower()
            kinds.append(media if media in (*MEDIA_TYPES,"text/plain","application/octet-stream") else "other")
        event["content_types"]=kinds
        parsed=[UTF8_TYPE.fullmatch(x) if len(x)<=256 else None for x in values[:9]]
        if len(values)>8 or any(m is None for m in parsed) or len({m.group(1).lower() for m in parsed})!=1:
            raise FetchError("ambiguous_header")
        event["content_type_normalized"]=True
        return parsed[0].group(1).lower()
    value=values[0] if values else ""
    typ=value.split(";",1)[0].strip().lower()
    if typ not in MEDIA_TYPES:
        raise FetchError("provider_content_type")
    return typ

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

def redirect_metadata(base,location):
    # Fixed categories only. Never return the raw Location, query values,
    # session identifiers, cookies, or arbitrary paths from the provider.
    if not isinstance(location,str) or not location:
        return {"redirect_origin":"missing","redirect_path":"missing"}
    try:
        p=urlsplit(urljoin(base,location))
        origin=urlsplit(base)
        host=p.hostname
        same=(p.scheme=="https" and host==origin.hostname and p.port in (None,443)
              and p.username is None and p.password is None)
        scope="same_origin" if same else "other_origin"
        path=p.path.casefold()
        if "captcha" in path or "/sorry/" in path or "captcha" in (host or ""):
            route="challenge"
        elif "login" in path or "signin" in path or "passport" in (host or "") or host=="login.live.com":
            route="login"
        elif "consent" in path or "consent" in (host or ""):
            route="consent"
        elif p.path=="/images/search":
            route="images_search"
        elif p.path=="/images/api/custom/knowledge":
            route="knowledge"
        elif p.path=="/":
            route="root"
        else:
            route="other"
        return {"redirect_origin":scope,"redirect_path":route}
    except (ValueError,TypeError):
        return {"redirect_origin":"invalid","redirect_path":"invalid"}

def exchange(transport,url,method,body=None,mime=None,trace=None):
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
        status=response.status
        duplicates=[key.lower() for key in CRITICAL_HEADERS if len(response.headers.get_all(key,[]))>1]
        event={"method":method,"http_status":status,"duplicate_headers":duplicates}
        if trace is not None:
            trace.append(event)
        if status in (301,302,303,307,308):
            # Do not parse/read the redirect body. Only Location matters for
            # this transaction; duplicate framing headers are not consumed.
            # Conflicting OR repeated Location stays fail-closed.
            locations=response.headers.get_all("Location",[])
            if len(locations)>1:
                event["redirect_path"]="ambiguous_location"
                raise FetchError("ambiguous_header")
            location=locations[0] if locations else ""
            event.update(redirect_metadata(t.url,location))
            return status,location,"","" 
        if status==200 and duplicates:
            # Even identical duplicate framing/encoding fields are rejected
            # for a body we actually consume. Diagnostics identify the field.
            raise FetchError("ambiguous_header")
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
    meta=redirect_metadata(base,location)
    if meta["redirect_path"]=="challenge":
        raise FetchError("provider_challenge")
    if meta["redirect_path"]=="login":
        raise FetchError("provider_login_required")
    if meta["redirect_path"]=="consent":
        raise FetchError("provider_consent_required")
    if meta!={"redirect_origin":"same_origin","redirect_path":"images_search"}:
        raise FetchError("provider_redirect_blocked")
    t=target(urljoin(base,location),"standard")
    if t.host!=host or t.scheme!="https" or urlsplit(t.url).path!="/images/search":
        raise FetchError("provider_redirect_blocked")
    return t.url

def result_page(transport,url,host,body,mime,trace):
    status,loc,typ,raw=exchange(transport,url,"POST",body,mime,trace)
    visited={url}
    gets=0
    # 301/302/303 may transition from POST to GET. Never resend pixels.
    # No 307/308, cross-origin or unrelated path; stop on loops or limit.
    while status in (301,302,303):
        nxt=validate_result_location(url,loc,host)
        if nxt in visited:
            raise FetchError("provider_redirect_loop")
        if gets>=MAX_RESULT_GETS:
            raise FetchError("provider_redirect_budget")
        visited.add(nxt)
        gets+=1
        url=nxt
        status,loc,typ,raw=exchange(transport,url,"GET",trace=trace)
    if status!=200:
        raise FetchError("provider_redirect_blocked")
    return url,typ,raw

def yandex(transport,data,mode,trace):
    # Request the overview for product: includes market and similar sections.
    params={"rpt":"imageview"}
    if mode=="duplicate":
        params["cbir_page"]="sites"
    elif mode=="visual_similarity":
        params["cbir_page"]="similar"
    url=YANDEX+"?"+urlencode(params)
    body,mime=multipart([("prg",b"1",None,None),("upfile",data,"image.jpg","image/jpeg")])
    _,typ,raw=result_page(transport,url,"yandex.com",body,mime,trace)
    if typ not in ("text/html","application/xhtml+xml"):
        raise FetchError("provider_content_type")
    return yandex_results(raw,mode)|{"http_status":200}

def bing(transport,data,mode,trace):
    url=BING+"?view=detailv2&iss=sbiupload"
    body,mime=multipart([("cbir",b"sbi",None,None),("imageBin",base64.b64encode(data),None,None)])
    final,typ,raw=result_page(transport,url,"www.bing.com",body,mime,trace)
    params=parse_qs(urlsplit(final).query,max_num_fields=40)
    values=params.get("insightsToken",[])
    token=values[0] if len(values)==1 else None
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
    status,loc,typ,raw=exchange(transport,url,"POST",body,mime,trace)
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
    trace=[]
    try:
        result=(yandex if provider=="yandex_cbir" else bing)(transport,data,mode,trace)
    except FetchError as exc:
        exc.visual_trace=trace
        raise
    except (ValueError,TypeError,KeyError,RecursionError,OSError,http.client.HTTPException):
        exc=FetchError("provider_failed")
        exc.visual_trace=trace
        raise exc from None
    # Limit pipe output; merge worker retains only normalized candidates.
    result["matches"]=result["matches"][:60]
    result["http_trace"]=trace
    return result

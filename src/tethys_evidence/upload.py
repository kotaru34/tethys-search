"""C006 single-destination POST executor, separate from the GET-only C005 broker.
Fixed provider endpoints and explicit profile binding. The production
operator still admits Standard only until the profile visual migration.
"""
import base64
import hashlib
import http.client
import json
import math
import re
import secrets
import ssl
import sys
from .reverse import trace_results
from tethys_search.fetch_policy import FetchError,target
from tethys_search.fetch_transport import Transport,Budget
from tethys_search.fetch_filters import blocked,DOMAINS,validate_allow
from tethys_search.fetch_snapshot import load_snapshot
from . import visual_path

BOUND_PROVIDERS=("google_lens","bing_visual")


def worker_result(request, transport, plain=None, executing=None):
    """Which path this worker uses for one request.

    Providers whose own plain path produced results are never routed to the executing path. The
    executing path is used only when this process can make its own top-level document; a worker in
    a namespace with no route cannot, so the plain path is kept and nothing is claimed for it.

    The paths are passed in so the decision is testable without a browser or a network; the real
    calls are used when they are not.
    """
    provider = request.get("provider")
    if plain is None:
        plain = lambda: visual_upload(request, transport)
    if executing is None:
        # Every argument named, so a positional call cannot shift the parameters.
        executing = lambda: visual_path.rows_for_provider(provider=provider,
                                                          image=request.get("url"),
                                                          profile=transport.profile,
                                                          mode=request.get("mode"),
                                                          allow=validate_allow([]),
                                                          max_results=request.get("max_results") or 20,
                                                          interfaces=visual_path.has_route())
    if provider not in BOUND_PROVIDERS:
        return plain()
    out = executing()
    if out is None:
        return plain()
    return out | {"http_status": None, "http_trace": []}


ENDPOINTS={"trace.moe":"https://api.trace.moe/search?anilistInfo",
           "tineye":"https://api.tineye.com/rest/search/"}
MAX_IMAGE=4*1024*1024
MAX_REPLY=1024*1024
MAX_REQUEST=6*1024*1024

def tineye_results(payload):
    if not isinstance(payload,dict) or payload.get("code")!=200 or not isinstance(payload.get("results"),dict):
        raise FetchError("provider_error")
    matches=payload["results"].get("matches")
    if not isinstance(matches,list):
        raise FetchError("provider_schema")
    out=[]
    seen=set()
    for match in matches[:25]:
        if not isinstance(match,dict):
            continue
        score=match.get("score")
        if type(score) not in (int,float) or not math.isfinite(score) or not 0<=score<=100:
            continue
        links=match.get("backlinks")
        if not isinstance(links,list):
            continue
        for link in links[:20]:
            if not isinstance(link,dict):
                continue
            raw=link.get("backlink")
            try:
                url=target(raw,"standard").url
            except (FetchError,ValueError,TypeError):
                continue
            if len(url)>2048 or url in seen:
                continue
            seen.add(url)
            out.append({"provider":"tineye","source_url":url,"score":round(score,3)})
            if len(out)>=20:
                break
        if len(out)>=20:
            break
    out.sort(key=lambda x:(-x["score"],x["source_url"]))
    return {"status":"ok" if out else "no_results","matches":out[:10]}

def prepare(row,*,profile="standard"):
    if not isinstance(row,dict) or set(row)!={"provider","profile","consent","image_b64","sha256","api_key"}:
        raise FetchError("invalid_request")
    provider=row["provider"]
    if not isinstance(provider,str) or provider not in ENDPOINTS or profile not in ("standard","private","tor") or row["profile"]!=profile or row["consent"] is not True or (provider=="tineye" and profile!="standard"):
        raise FetchError("provider_not_admitted")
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
    key=row["api_key"]
    if provider=="trace.moe":
        if key is not None:
            raise FetchError("unexpected_api_key")
        return provider,data,{"Content-Type":"image/jpeg"}
    if not isinstance(key,str) or not re.fullmatch(r"[!-~]{1,256}",key):
        raise FetchError("provider_key_required")
    boundary="tethys-"+secrets.token_hex(24)
    if boundary.encode() in data:
        raise FetchError("multipart_boundary")
    body=(f'--{boundary}\r\nContent-Disposition: form-data; name="image_upload"; filename="image.jpg"\r\n'
          'Content-Type: image/jpeg\r\n\r\n').encode()+data+b"\r\n"
    for name,value in (("limit","10"),("sort","score"),("order","desc")):
        body+=f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    body+=f"--{boundary}--\r\n".encode()
    return provider,body,{"Content-Type":"multipart/form-data; boundary="+boundary,"x-api-key":key}

def upload(row,transport):
    provider,body,headers=prepare(row,profile=transport.profile)
    t=target(ENDPOINTS[provider],transport.profile,transport.extra)
    reason=blocked(t.url,domains=transport.domains)
    if reason:
        raise FetchError(reason)
    transport.budget.request()
    transport.budget.add(len(body))
    sock=transport.connect(t) # C005 validated A records + pinned socket + TLS/SNI
    conn=http.client.HTTPConnection(t.host,t.port,timeout=transport.budget.remaining())
    conn.sock=sock
    conn.auto_open=0
    response=None
    try:
        conn.request("POST",t.path,body=body,headers=headers|{"Host":t.host,
                     "Accept":"application/json","Accept-Encoding":"identity","Connection":"close",
                     "User-Agent":"TethysSearch/1.0"})
        response=http.client.HTTPResponse(sock,method="POST")
        response.begin()
        status=response.status
        if status!=200:
            return {"status":"rate_limited" if status==429 else "blocked" if status in (401,403) else "unavailable",
                    "provider":provider,"http_status":status,
                    "error":"provider_redirect" if 300<=status<400 else "provider_http"}
        if sum(len(k)+len(v) for k,v in response.getheaders())>65536:
            raise FetchError("header_budget")
        for key in ("Content-Type","Content-Length","Transfer-Encoding","Content-Encoding"):
            if len(response.headers.get_all(key,[]))>1:
                raise FetchError("ambiguous_header")
        if response.getheader("Content-Encoding","identity").strip().lower() not in ("","identity"):
            raise FetchError("unsupported_content_encoding")
        if response.getheader("Content-Type","").split(";",1)[0].strip().lower()!="application/json":
            raise FetchError("provider_content_type")
        length=response.getheader("Content-Length")
        transfer=response.getheader("Transfer-Encoding","").strip().lower()
        if transfer not in ("","chunked") or (transfer and length is not None):
            raise FetchError("ambiguous_framing")
        if length is not None and (not length.isdecimal() or int(length)>MAX_REPLY):
            raise FetchError("body_budget")
        buf=bytearray()
        while True:
            sock.settimeout(transport.budget.remaining())
            part=response.read1(65536)
            if not part:
                break
            buf.extend(part)
            transport.budget.add(len(part))
            if len(buf)>MAX_REPLY:
                raise FetchError("body_budget")
        if length is not None and len(buf)!=int(length):
            raise FetchError("incomplete_body")
        payload=json.loads(buf)
        result=trace_results(payload) if provider=="trace.moe" else tineye_results(payload)
        return result|{"provider":provider,"http_status":200}
    finally:
        if response is not None:
            response.close()
        conn.close()

def fetch_public_image(row,transport):
    # Explicit bounded raster input retrieval, separate from generic browser
    # subresource policy. Never retrieve a URL with credentials/query or a
    # local/IPv6 target. Redirects fail closed. No upload occurs here.
    if not isinstance(row,dict) or set(row)!={"operation","url"} or row["operation"]!="fetch_public_image":
        raise FetchError("invalid_request")
    if transport.profile not in ("standard","private","tor"):
        raise FetchError("provider_not_admitted")
    from urllib.parse import urlsplit
    t=target(row["url"],transport.profile,transport.extra)
    if t.scheme!="https" or t.literal or t.onion or urlsplit(t.url).query or len(t.url)>2048:
        raise FetchError("public_image_url_required")
    reply=transport.get(t.url,follow=False,limit=2*1024*1024)
    if reply.status!=200:
        return {"status":"unavailable","error":"image_http_status","http_status":reply.status}
    mime=reply.headers.get("content-type","").split(";",1)[0].strip().lower()
    if mime not in ("image/jpeg","image/png","image/webp"):
        return {"status":"unavailable","error":"image_content_type","http_status":reply.status}
    return {"status":"ok","data_b64":base64.b64encode(reply.body).decode("ascii"),
            "mime":mime,"bytes":len(reply.body),"http_status":reply.status,
            "cache_ttl_seconds":min(120,max(0,reply.cache_ttl)) if type(getattr(reply,"cache_ttl",None)) is int else 0}

def worker_transport(row,domains):
    """Only trusted operator envelope selects the route. No user-supplied proxy."""
    import ipaddress
    if not isinstance(row,dict) or set(row) not in ({"request","dns","extra"},{"request","dns","extra","profile","tor_proxy","namespace_inode"}):
        raise FetchError("invalid_request")
    profile=row.get("profile","standard")
    proxy=row.get("tor_proxy")
    if profile!="standard":
        import os
        inode=row.get("namespace_inode")
        if type(inode) is not int or inode<=0 or os.stat("/proc/self/ns/net").st_ino!=inode:
            raise FetchError("visual_namespace_mismatch")
    elif "namespace_inode" in row:
        raise FetchError("invalid_request")
    if profile not in ("standard","private","tor"):
        raise FetchError("provider_not_admitted")
    if profile=="tor":
        if not isinstance(proxy,list) or len(proxy)!=2 or not isinstance(proxy[0],str) or type(proxy[1]) is not int or proxy[1]!=9050:
            raise FetchError("invalid_proxy_binding")
        try:
            address=ipaddress.IPv4Address(proxy[0])
        except ValueError:
            raise FetchError("invalid_proxy_binding") from None
        # The installed C004 worker uses the fixed benchmark-range transit
        # address in c004_config.TRANSIT["tor"][1], not an RFC1918 proxy.
        if address!=ipaddress.IPv4Address("198.19.240.13"):
            raise FetchError("invalid_proxy_binding")
    elif proxy is not None:
        raise FetchError("invalid_proxy_binding")
    request=row["request"]
    if not isinstance(request,dict):
        raise FetchError("invalid_request")
    if request.get("operation")!="fetch_public_image" and request.get("profile")!=profile:
        raise FetchError("provider_not_admitted")
    if profile!="standard" and request.get("provider") not in (None,"trace.moe","iqdb"):
        raise FetchError("provider_not_admitted")
    return Transport(profile,row["dns"],tuple(ipaddress.IPv4Network(x) for x in row["extra"]),
                     tor_proxy=proxy,budget=Budget(35),domains=domains)

def main():
    # Trusted operator supplies only C005-derived network configuration.
    # The untrusted original image is never parsed in this network worker.
    try:
        import os
        import ipaddress
        if os.geteuid()==0:
            raise FetchError("unprivileged_worker_required")
        data=sys.stdin.buffer.read(MAX_REQUEST+1)
        if len(data)>MAX_REQUEST:
            raise FetchError("request_budget")
        row=json.loads(data)
        domains=DOMAINS|load_snapshot("/usr/local/lib/tethys-search-c005/filter-domains.json")
        transport=worker_transport(row,domains)
        request=row["request"]
        if isinstance(request,dict) and request.get("operation")=="fetch_public_image":
            result=fetch_public_image(request,transport)
        elif isinstance(request,dict) and request.get("operation")=="visual_upload":
            try:
                from .visual_transport import visual_upload
            except (ImportError,SyntaxError):
                raise FetchError("visual_module_import_failed") from None
            result=worker_result(request,transport)
        else:
            from .provider_policy import require_live_upload
            if not isinstance(request,dict):
                raise FetchError("invalid_request")
            require_live_upload(request.get("provider"),request.get("api_key"))
            result=upload(request,transport)
    except FetchError as exc:
        result={"status":"unavailable","error":exc.code}
        if hasattr(exc,"visual_trace"):
            result["http_trace"]=exc.visual_trace
            if exc.visual_trace:
                result["http_status"]=exc.visual_trace[-1]["http_status"]
    except TimeoutError:
        result={"status":"unavailable","error":"timeout"}
    except ssl.SSLError:
        result={"status":"unavailable","error":"tls_failed"}
    except (OSError,http.client.HTTPException):
        result={"status":"unavailable","error":"transport_failed"}
    except (ValueError,TypeError,KeyError,RecursionError):
        result={"status":"unavailable","error":"provider_failed"}
    except Exception:
        result={"status":"unavailable","error":"worker_failed"}
    print(json.dumps(result,ensure_ascii=True,separators=(",",":")),flush=True)
    return 0

if __name__=="__main__":
    sys.exit(main())


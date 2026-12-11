"""Bounded raster thumbnail candidate, not an enabled HTTP endpoint.

The existing authenticated ingress remains responsible for authorization.
A trusted future adapter supplies the exact native SearXNG signature secret
and the already guarded network/offline workers. No secret file I/O, raw
external URL logging, direct network, provider upload, or active route here.
"""
import base64
import hashlib
import hmac
import io
import re
from urllib.parse import parse_qsl
from .attachments import sanitize_image,AttachmentError
from .thumbnail_policy import thumbnail_target

MAX_QUERY=8192
MAX_SOURCE=2*1024*1024
MAX_JPEG=64*1024
MAX_EDGE=320
HEX=re.compile(r"[a-f0-9]{64}\Z")
BAD_ESCAPE=re.compile(r"%(?![0-9a-fA-F]{2})")

def signed_thumbnail_url(query,secret):
    # Match the pinned upstream webutils.new_hmac on the decoded URL
    # before canonicalization; the HMAC never replaces URL/DNS policy.
    if not isinstance(query,str) or not 1<=len(query)<=MAX_QUERY or BAD_ESCAPE.search(query):
        raise ValueError("thumbnail_query")
    if not isinstance(secret,str) or not 1<=len(secret)<=1024:
        raise ValueError("thumbnail_configuration")
    try:
        pairs=parse_qsl(query,keep_blank_values=True,strict_parsing=True,
                        encoding="utf-8",errors="strict",max_num_fields=2)
    except (ValueError,UnicodeError):
        raise ValueError("thumbnail_query") from None
    if len(pairs)!=2 or {k for k,_ in pairs}!={"url","h"}:
        raise ValueError("thumbnail_query")
    fields=dict(pairs)
    raw,sig=fields["url"],fields["h"]
    if not 1<=len(raw)<=2048 or not HEX.fullmatch(sig):
        raise ValueError("thumbnail_signature")
    expected=hmac.new(secret.encode("utf-8"),raw.encode("utf-8"),hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,sig):
        raise ValueError("thumbnail_signature")
    return thumbnail_target(raw)[0]

def thumbnail_raster(raw):
    # Decode and strip metadata using the existing offline image pipeline.
    # This function must run in that same isolated worker, not nginx.
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_SOURCE:
        raise AttachmentError("attachment_size")
    image=sanitize_image(raw)
    from PIL import Image
    with Image.open(io.BytesIO(image.content)) as source:
        source.thumbnail((MAX_EDGE,MAX_EDGE),Image.Resampling.LANCZOS)
        buf=io.BytesIO()
        source.save(buf,format="JPEG",quality=75,optimize=True)
        result=buf.getvalue()
    if not 1<=len(result)<=MAX_JPEG:
        raise AttachmentError("image_output_budget")
    return result

def render_signed_thumbnail(query,secret,network,offline):
    """Pure orchestration with dependency-injected *existing* workers.
    Validate the native signature before making a single guarded acquisition.
    Return only bounded JPEG bytes or a fixed failure; never reflect URLs.
    """
    try:
        url=signed_thumbnail_url(query,secret)
    except (ValueError,TypeError,UnicodeError):
        return {"status":"blocked","error":"thumbnail_not_admitted"}
    return render_thumbnail_url(url,network,offline)

def render_thumbnail_url(url,network,offline):
    """Trusted internal operator lane; URL validation remains mandatory.
    Worker invocation errors propagate so the root broker can retain its
    existing fault semantics; only malformed returned data is classified.
    """
    try:
        canonical,kind=thumbnail_target(url)
        if canonical!=url:
            raise ValueError("thumbnail_url")
    except (ValueError,TypeError,UnicodeError):
        return {"status":"blocked","error":"thumbnail_not_admitted"}
    fetched=network({"operation":"fetch_public_image" if kind=="direct" else "fetch_thumbnail_image","url":url})
    try:
        if not isinstance(fetched,dict) or fetched.get("status")!="ok":
            return {"status":"unavailable","error":"thumbnail_acquisition"}|acquisition_detail(fetched)
        data=fetched.get("data_b64")
        if (fetched.get("mime") not in ("image/jpeg","image/png","image/webp")
                or not isinstance(data,str) or not 1<=len(data)<=4*((MAX_SOURCE+2)//3)):
            return {"status":"unavailable","error":"thumbnail_acquisition"}
        raw=base64.b64decode(data,validate=True)
        if not 1<=len(raw)<=MAX_SOURCE:
            return {"status":"unavailable","error":"thumbnail_acquisition"}
    except (ValueError,TypeError,KeyError,RecursionError):
        return {"status":"unavailable","error":"thumbnail_acquisition"}
    # The offline callable is outside the returned-payload exception handler.
    # A worker runtime error is never a successful cleanup or cached response.
    result=offline({"operation":"thumbnail_raster","data_b64":data})
    try:
        if not isinstance(result,dict) or result.get("status")!="ok" or result.get("mime")!="image/jpeg":
            return {"status":"unavailable","error":"thumbnail_normalization"}
        encoded=result.get("data_b64")
        if not isinstance(encoded,str) or not 1<=len(encoded)<=4*((MAX_JPEG+2)//3):
            return {"status":"unavailable","error":"thumbnail_normalization"}
        jpeg=base64.b64decode(encoded,validate=True)
        if not 1<=len(jpeg)<=MAX_JPEG or not jpeg.startswith(b"\xff\xd8") or not jpeg.endswith(b"\xff\xd9"):
            return {"status":"unavailable","error":"thumbnail_normalization"}
        ttl=fetched.get("cache_ttl_seconds",0)
        return {"status":"ok","mime":"image/jpeg","data":jpeg,"bytes":len(jpeg),
                "cache_ttl_seconds":min(60,max(0,ttl)) if type(ttl) is int else 0}
    except (ValueError,TypeError,KeyError,RecursionError):
        return {"status":"unavailable","error":"thumbnail_failed"}

ACQUISITION_REASONS=frozenset(("image_http_status","image_content_type","public_image_url_required","thumbnail_url",
    "dns_failed","dns_no_ipv4","destination_blocked","tls_failed","timeout","deadline","transport_failed",
    "body_budget","byte_budget","header_budget","invalid_length","incomplete_body","unsupported_content_encoding",
    "invalid_compression","ambiguous_framing","ambiguous_header","subresource_redirect_blocked","invalid_redirect",
    "https_downgrade","tracker_domain","provider_failed","worker_failed"))

def acquisition_detail(row):
    if not isinstance(row,dict):
        return {}
    code=row.get("acquisition_reason",row.get("error"))
    status=row.get("http_status")
    out={}
    if isinstance(code,str) and code in ACQUISITION_REASONS:
        out["acquisition_reason"]=code
    if type(status) is int and 100<=status<=599:
        out["http_status"]=status
    return out

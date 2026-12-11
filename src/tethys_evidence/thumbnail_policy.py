"""Separate narrow query policy for provider thumbnail URLs, not visual uploads."""
import re
from urllib.parse import urlsplit,parse_qsl
from tethys_search.fetch_policy import FetchError,target
from .gateway_contract import public_image_url

BAD_ESCAPE=re.compile(r"%(?![0-9a-fA-F]{2})")
BING=re.compile(r"tse[1-4]\.mm\.bing\.net\Z")
GOOGLE=re.compile(r"encrypted-tbn[0-3]\.gstatic\.com\Z")

def thumbnail_target(raw):
    """Return canonical URL and fixed provider class; no DNS or I/O.

    Known CDN formats are candidate-only until measured on live samples.
    Do not accept arbitrary query-bearing URLs or nested destination URLs.
    """
    if not isinstance(raw,str) or not 1<=len(raw)<=2048 or "#" in raw or BAD_ESCAPE.search(raw):
        raise ValueError("thumbnail_url")
    try:
        p=urlsplit(raw)
        if not p.query:
            return public_image_url(raw),"direct"
        t=target(raw,"standard")
        if t.scheme!="https" or t.literal or t.onion or len(t.url)>2048:
            raise ValueError("thumbnail_url")
        pairs=parse_qsl(p.query,keep_blank_values=True,strict_parsing=True,encoding="utf-8",errors="strict",max_num_fields=16)
        fields=dict(pairs)
        if len(pairs)!=len(fields) or not all(v and len(v)<=256 for v in fields.values()):
            raise ValueError("thumbnail_url")
        if BING.fullmatch(t.host) and p.path=="/th":
            if not re.fullmatch(r"OIP\.[A-Za-z0-9_-]{8,128}",fields.get("id","")):
                raise ValueError("thumbnail_url")
            if not set(fields)<={"id","pid","w","h","c","r","o","rs","qlt","dpr"}:
                raise ValueError("thumbnail_url")
            for k,v in fields.items():
                if k=="id":
                    continue
                if k=="pid":
                    if v not in ("Api","1.7","ImgDet"):
                        raise ValueError("thumbnail_url")
                elif k=="dpr":
                    if not re.fullmatch(r"[1-4](?:\.[0-9]{1,2})?",v):
                        raise ValueError("thumbnail_url")
                elif not re.fullmatch(r"[0-9]{1,4}",v) or int(v)>4096:
                    raise ValueError("thumbnail_url")
            return t.url,"bing_cdn"
        if GOOGLE.fullmatch(t.host) and p.path=="/images":
            if not set(fields)<={"q","usqp"} or not re.fullmatch(r"tbn:[A-Za-z0-9_-]{8,200}",fields.get("q","")):
                raise ValueError("thumbnail_url")
            if "usqp" in fields and not re.fullmatch(r"[A-Za-z0-9_=-]{1,64}",fields["usqp"]):
                raise ValueError("thumbnail_url")
            return t.url,"google_cdn"
        raise ValueError("thumbnail_url")
    except (FetchError,ValueError,TypeError,UnicodeError):
        raise ValueError("thumbnail_url") from None

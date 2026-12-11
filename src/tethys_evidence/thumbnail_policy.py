"""Separate narrow query policy for provider thumbnail URLs, not visual uploads."""
import re
from urllib.parse import urlsplit,parse_qsl
from tethys_search.fetch_policy import FetchError,target
from .gateway_contract import public_image_url

BAD_ESCAPE=re.compile(r"%(?![0-9a-fA-F]{2})")
BING=re.compile(r"(?:tse[1-4]\.mm\.bing\.net|th\.bing\.com|www\.bing\.com)\Z")
BING_ID=re.compile(r"OIP\.[A-Za-z0-9_-]{8,128}\Z")
BING_PATH_ID=re.compile(r"/th/id/(OIP\.[A-Za-z0-9_-]{8,128})\Z")
GOOGLE=re.compile(r"encrypted-tbn[0-3]\.gstatic\.com\Z")

class ThumbnailPolicyError(ValueError):
    def __init__(self,reason):
        super().__init__("thumbnail_url")
        self.reason=reason

def deny(reason):
    raise ThumbnailPolicyError(reason)

def thumbnail_target(raw):
    """Return canonical URL and fixed provider class; no DNS or I/O.

    Known CDN formats are candidate-only until measured on live samples.
    Do not accept arbitrary query-bearing URLs or nested destination URLs.
    """
    if not isinstance(raw,str) or not 1<=len(raw)<=2048 or "#" in raw or BAD_ESCAPE.search(raw):
        deny("url_syntax")
    try:
        p=urlsplit(raw)
        if not p.query:
            return public_image_url(raw),"direct"
        t=target(raw,"standard")
        if t.scheme!="https" or t.literal or t.onion or len(t.url)>2048:
            deny("destination_syntax")
        pairs=parse_qsl(p.query,keep_blank_values=True,strict_parsing=True,encoding="utf-8",errors="strict",max_num_fields=16)
        fields=dict(pairs)
        if len(pairs)!=len(fields) or not all(v and len(v)<=256 for v in fields.values()):
            deny("query_shape")
        path_id=BING_PATH_ID.fullmatch(p.path)
        if BING.fullmatch(t.host) and (p.path=="/th" or path_id):
            if path_id:
                # The current Bing image-grid CDN embeds the image ID in
                # its path. Reject conflicting/duplicate query identifiers.
                if "id" in fields:
                    deny("bing_id_shape")
            elif not BING_ID.fullmatch(fields.get("id","")):
                deny("bing_id_shape")
            if not set(fields)<={"id","pid","w","h","c","r","o","rs","qlt","dpr"}:
                deny("bing_unknown_fields")
            for k,v in fields.items():
                if k=="id":
                    continue
                if k=="pid":
                    if v not in ("Api","1.7","1.20","3.1","ImgDet"):
                        deny("bing_display_value")
                elif k=="dpr":
                    if not re.fullmatch(r"[1-4](?:\.[0-9]{1,2})?",v):
                        deny("bing_display_value")
                elif not re.fullmatch(r"[0-9]{1,4}",v) or int(v)>4096:
                    deny("bing_display_value")
            return t.url,"bing_cdn"
        if GOOGLE.fullmatch(t.host) and p.path=="/images":
            if not set(fields)<={"q","usqp"}:
                deny("google_unknown_fields")
            if not re.fullmatch(r"tbn:[A-Za-z0-9_-]{8,200}",fields.get("q","")):
                deny("google_id_shape")
            if "usqp" in fields and not re.fullmatch(r"[A-Za-z0-9_=-]{1,64}",fields["usqp"]):
                deny("google_display_value")
            return t.url,"google_cdn"
        deny("unknown_cdn_or_path")
    except ThumbnailPolicyError:
        raise
    except (FetchError,ValueError,TypeError,UnicodeError):
        raise ThumbnailPolicyError("url_or_query_invalid") from None

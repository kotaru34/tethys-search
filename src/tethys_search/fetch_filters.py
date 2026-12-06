"""Small deterministic ad/tracker policy: domain suffixes and bounded URL tokens.
Not a full ABP engine. No network updates at request time.
"""
from urllib.parse import urlsplit,unquote
from .fetch_policy import FetchError

DOMAINS=frozenset("""
doubleclick.net googlesyndication.com googleadservices.com google-analytics.com
googletagmanager.com googletagservices.com adservice.google.com
adnxs.com adsrvr.org rubiconproject.com pubmatic.com openx.net
criteo.com criteo.net taboola.com outbrain.com
scorecardresearch.com quantserve.com hotjar.com hotjar.io
segment.io segment.com amplitude.com mixpanel.com
ads-twitter.com analytics.twitter.com connect.facebook.net
amazon-adsystem.com advertising.com adform.net
adroll.com demdex.net 2mdn.net moengage.com
""".split())
PATHS=("/analytics.js","/gtag/js","/gtm.js","/pixel.gif","/tracking.js",
       "/adserver/","/adsbygoogle.js","/beacon/","/collect?v=")
MEDIA=frozenset(("image","media","font","websocket","eventsource","manifest","ping"))

def blocked(url,resource="document",allow=(),enabled=True):
    try:
        p=urlsplit(url)
        host=(p.hostname or "").rstrip(".").lower().encode("idna").decode("ascii")
    except (ValueError,UnicodeError):
        return "invalid_url"
    # Media budget is separate from the adblock switch.
    if resource in MEDIA:
        return "media_budget"
    if not enabled:
        return None
    if host in allow: # exact host only, never bypass URL/network policy
        return None
    if any(host==x or host.endswith("."+x) for x in DOMAINS):
        return "tracker_domain"
    path=unquote(p.path+"?"+p.query).lower()
    if resource!="document" and any(x in path for x in PATHS):
        return "tracker_path"
    return None

def validate_allow(values):
    if not isinstance(values,list) or len(values)>8:
        raise FetchError("invalid_adblock_exceptions")
    from .fetch_policy import target
    return tuple(target("https://"+v,"standard").host for v in values
                 if isinstance(v,str) and not any(x in v for x in "/@:#?[]%") and v)

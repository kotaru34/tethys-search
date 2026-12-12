"""Classify actual fixed public fetch evidence without retaining page content."""
from tethys_search.fetch_policy import FetchError,target
from urllib.parse import urlsplit

TOR_HOME="http://2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion/"
DEBIAN_ABOUT="http://5ekxbftvqg26oir5wle3p27ax3wksbxcecnm6oemju7bjra2pn26s3qd.onion/intro/about.en.html"

def observe(result,role,url,markers=()):
    if not isinstance(result,dict):
        result={}
    text=result.get("markdown","")
    text=text if isinstance(text,str) else ""
    identity=False
    try:
        final=target(result.get("url"),role)
        requested=target(url,role)
        identity=final.onion==requested.onion and (not requested.onion or final.host==requested.host)
    except (FetchError,ValueError,TypeError):
        pass
    reached=(result.get("http_status")==200 and result.get("profile")==role and identity)
    marker_match=all(marker.casefold() in text.casefold() for marker in markers)
    extracted=(reached and result.get("status") in ("ok","partial") and len(text.strip())>=100
               and marker_match and result.get("error") not in ("access_interstitial","no_extracted_text")
               and "access_interstitial" not in (result.get("warnings") or []))
    method=result.get("method")
    return {"status":result.get("status"),"profile":result.get("profile"),"http_status":result.get("http_status"),
            "chars":len(text),"error":result.get("error"),"origin_matches":identity,
            "http_observed":reached,"content_observed":extracted,
            "marker_match":marker_match if markers else None,
            "method":method if method in ("dom_markdown","trafilatura","plain_text","json","chromium+dom_markdown","chromium+trafilatura") else None,
            "warning_count":len(result["warnings"]) if isinstance(result.get("warnings"),list) else 0}

"""Candidate Standard-only semantic search. Engine pools are pinned names,
not a claim that every engine is enabled or available on the guest."""
import unicodedata
from urllib.parse import urlsplit
from .visual_normalize import clean_text,source_url

ENGINE_POOLS={
    "standard":("duckduckgo","brave","bing","wikipedia","wikidata"),
    "wiki":("wikipedia","wikidata"),
    "git":("github",),
    "tech":("github","stackoverflow","arch linux wiki"),
    "image":("bing images","duckduckgo images"),
    "video":("youtube","bing videos","duckduckgo videos"),
}

# Optional market scope is part of ordinary text search, not a commerce API.
# Explicit IDs distinguish regional domains; no automatic locale inference.
MARKETS={
    "aliexpress":"aliexpress.com",
    "amazon_de":"amazon.de",
    "ebay_de":"ebay.de",
    "ebay_com":"ebay.com",
    "kleinanzeigen":"kleinanzeigen.de",
}
MARKET_ENGINES=("duckduckgo","brave","bing")

def market_host(url,market):
    host=urlsplit(url).hostname or ""
    domain=MARKETS[market]
    return host==domain or host.endswith("."+domain)

def search_fields(query,category,market=None):
    if not isinstance(category,str) or category not in ENGINE_POOLS:
        raise ValueError("invalid_category")
    if not isinstance(query,str) or not 1<=len(query)<=500:
        raise ValueError("invalid_query")
    q=unicodedata.normalize("NFKC",query)
    # SearXNG raw !engine/!!bang, :language and #tag controls are not
    # model-facing selectors. Conservative reject rather than rewrite.
    if not q.strip() or len(q)>500 or any(unicodedata.category(c).startswith("C") for c in q) or any(c in q for c in "!") or any(t.startswith((":","#")) for t in q.split()):
        raise ValueError("invalid_query")
    if market is not None:
        if category!="standard" or not isinstance(market,str) or market not in MARKETS:
            raise ValueError("invalid_market")
        # A site restriction is a discovery hint, not proof of enforcement.
        # normalize_search independently verifies the returned hostname.
        return {"q":"site:"+MARKETS[market]+" "+q,"format":"json","engines":",".join(MARKET_ENGINES),"safesearch":"1"}
    return {"q":q,"format":"json","engines":",".join(ENGINE_POOLS[category]),"safesearch":"1"}

def normalize_search(payload,category,limit,market=None):
    if category not in ENGINE_POOLS or type(limit) is not int or not 1<=limit<=20:
        raise ValueError("invalid_limit")
    if not isinstance(payload,dict) or not isinstance(payload.get("results"),list):
        raise ValueError("search_schema")
    if market is not None and (category!="standard" or not isinstance(market,str) or market not in MARKETS):
        raise ValueError("invalid_market")
    allowed=set(MARKET_ENGINES if market is not None else ENGINE_POOLS[category])
    results=[]
    seen=set()
    foreign=0
    outside_market=0
    for hit in payload["results"][:100]:
        if not isinstance(hit,dict):
            continue
        engines=hit.get("engines",[])
        names={x for x in engines[:32] if isinstance(x,str)} if isinstance(engines,list) else set()
        if isinstance(hit.get("engine"),str):
            names.add(hit["engine"])
        if not names or not names<=allowed:
            foreign+=1
            continue
        url=source_url(hit.get("url"))
        title=clean_text(hit.get("title"),300)
        if not url or not title or url in seen:
            continue
        if market is not None and not market_host(url,market):
            outside_market+=1
            continue
        seen.add(url)
        row={"url":url,"title":title,"snippet":clean_text(hit.get("content"),800),
             "engines":sorted(names),"profile":"standard"}
        if category=="image":
            # Reference only, not a thumbnail fetch or upload permission.
            img=source_url(hit.get("img_src"))
            if img:
                row["image_url"]=img
        if market is not None:
            row.update({"market":market,"availability_verified":False,"identity_verified":False})
        results.append(row)
        if len(results)>=limit:
            break
    errors=payload.get("unresponsive_engines")
    count=len(errors) if isinstance(errors,list) else None
    status=("partial" if foreign or count else "ok") if results else ("unavailable" if foreign or count or count is None else "no_results")
    result={"status":status,"profile":"standard","category":category,"results":results,
            "foreign_rows":foreign,"unresponsive_engines":count}
    if market is not None:
        result.update({"market":market,"outside_market_rows":outside_market,
                       "result_kind":"market_references","availability_verified":False,"identity_verified":False})
    return result

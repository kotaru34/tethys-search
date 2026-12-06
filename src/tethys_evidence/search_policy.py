"""Candidate Standard-only semantic search. Engine pools are pinned names,
not a claim that every engine is enabled or available on the guest."""
import unicodedata
from tethys_search.fetch_policy import FetchError,target
from .visual_normalize import clean_text,source_url

ENGINE_POOLS={
    "standard":("duckduckgo","brave","bing","wikipedia","wikidata"),
    "wiki":("wikipedia","wikidata"),
    "git":("github",),
    "tech":("github","stackoverflow","arch linux wiki"),
    "image":("bing images","duckduckgo images"),
    "video":("youtube","bing videos","duckduckgo videos"),
}

def search_fields(query,category):
    if not isinstance(category,str) or category not in ENGINE_POOLS:
        raise ValueError("invalid_category")
    if not isinstance(query,str) or not 1<=len(query)<=500:
        raise ValueError("invalid_query")
    q=unicodedata.normalize("NFKC",query)
    # SearXNG raw !engine/!!bang, :language and #tag controls are not
    # model-facing selectors. Conservative reject rather than rewrite.
    if not q.strip() or len(q)>500 or any(unicodedata.category(c).startswith("C") for c in q) or any(c in q for c in "!") or any(t.startswith((":","#")) for t in q.split()):
        raise ValueError("invalid_query")
    return {"q":q,"format":"json","engines":",".join(ENGINE_POOLS[category]),"safesearch":"1"}

def normalize_search(payload,category,limit):
    if category not in ENGINE_POOLS or type(limit) is not int or not 1<=limit<=20:
        raise ValueError("invalid_limit")
    if not isinstance(payload,dict) or not isinstance(payload.get("results"),list):
        raise ValueError("search_schema")
    allowed=set(ENGINE_POOLS[category])
    results=[]
    seen=set()
    foreign=0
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
        seen.add(url)
        row={"url":url,"title":title,"snippet":clean_text(hit.get("content"),800),
             "engines":sorted(names),"profile":"standard"}
        if category=="image":
            # Reference only, not a thumbnail fetch or upload permission.
            img=source_url(hit.get("img_src"))
            if img:
                row["image_url"]=img
        results.append(row)
        if len(results)>=limit:
            break
    errors=payload.get("unresponsive_engines")
    count=len(errors) if isinstance(errors,list) else None
    status=("partial" if foreign or count else "ok") if results else ("unavailable" if foreign or count or count is None else "no_results")
    return {"status":status,"profile":"standard","category":category,"results":results,
            "foreign_rows":foreign,"unresponsive_engines":count}

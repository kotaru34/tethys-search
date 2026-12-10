"""Bounded evidence ingestion from the existing SearXNG response.
Infobox content is an extract/description from the aggregator, not a
freshly fetched page. No arbitrary attributes or external links as facts.
"""
from urllib.parse import urlsplit,urlunsplit
import re
from .search_policy import normalize_search
from .visual_normalize import clean_text,source_url
from .lookup import tokens

WIKI_ENGINES=frozenset(("wikipedia","wikidata"))

def wiki_entity(raw):
    url=source_url(raw)
    if not url:
        return None
    p=urlsplit(url)
    host=p.hostname or ""
    if p.query or p.scheme not in ("https","http"):
        return None
    if re.fullmatch(r"[a-z0-9-]+(?:\.m)?\.wikipedia\.org",host) and p.path.startswith("/wiki/") and len(p.path)>6:
        return urlunsplit(("https",host,p.path,"",""))
    if host in ("www.wikidata.org","wikidata.org") and re.fullmatch(r"/(?:wiki|entity)/Q[1-9][0-9]*",p.path):
        return "https://www.wikidata.org/wiki/"+p.path.rsplit("/",1)[1]
    return None

def structured_rows(payload,category,query):
    if category not in ("standard","wiki"):
        return []
    boxes=payload.get("infoboxes",[])
    if not isinstance(boxes,list):
        return []
    q=set(tokens(query))
    rows=[]
    for box in boxes[:12]:
        if not isinstance(box,dict):
            continue
        engines=box.get("engines",[])
        names={e for e in engines[:16] if isinstance(e,str)} if isinstance(engines,list) else set()
        if isinstance(box.get("engine"),str):
            names.add(box["engine"])
        if not names or not names<=WIKI_ENGINES:
            continue
        url=wiki_entity(box.get("id"))
        links=box.get("urls",[])
        if not url or not isinstance(links,list) or not any(isinstance(x,dict) and wiki_entity(x.get("url"))==url for x in links[:32]):
            continue
        title=clean_text(box.get("infobox"),500)
        body=clean_text(box.get("content"),12000)
        if not title or not body or not q.intersection(tokens(title+" "+body)):
            continue
        # The ID is the entity reference. Merged Wikipedia/Wikidata
        # infoboxes may have mixed provenance; never infer content origin
        # from the aggregator's primary-engine weight.
        rows.append({"profile":"standard","url":url,"title":title,"text":body,"kind":"structured"})
        if len(rows)>=6:
            break
    return rows

def ingest(payload,category,query,limit):
    normalized=normalize_search(payload,category,limit)
    sources=[]
    targets={}
    for hit in normalized["results"][:12]:
        url=hit["url"]
        title=hit["title"]
        targets.setdefault(url,{"url":url,"title":title})
        if hit["snippet"].strip():
            sources.append({"profile":"standard","url":url,"title":title,
                            "text":hit["snippet"],"kind":"snippet"})
    boxes=structured_rows(payload,category,query)
    for box in boxes:
        targets.setdefault(box["url"],{"url":box["url"],"title":box["title"]})
        sources.append(box)
    # Prefer entity pages for wiki lookups; otherwise keep original search rank.
    fetch_targets=list(targets.values())
    if category=="wiki":
        fetch_targets.sort(key=lambda hit:wiki_entity(hit["url"]) is None)
    return sources,fetch_targets,{"search_sources":len(targets),"snippet_sources":len(sources)-len(boxes),
                                  "structured_sources":len(boxes),
                                  "unresponsive_engines":normalized["unresponsive_engines"],
                                  "search_status":normalized["status"]}

"""Fast, extractive lookup: one capped SearXNG fan-out, no page fetching.
Grouping uses lexical similarity only; it does not certify entity identity.
"""
import json
import re
import time
from urllib.parse import urlsplit,unquote
from tethys_remote.quality import terms,host,url_key,normalized_title
from tethys_evidence.lookup import NUM
from .measure import normalize
from .policy import POOLS
from tethys_evidence.lookup_ingest import structured_rows,wiki_entity

FAST_POOLS={
    "standard":("duckduckgo","seznam","wikipedia"),
    "tech":("duckduckgo","seznam"),
    "wiki":("wikipedia","wikidata"),
    "git":("github",),
}
ENGINE_TIMEOUT=2.0
HTTP_TIMEOUT=4
DEFAULT_CHARS=1100
MAX_GROUPS=5
NOISE=set("official home website site page information latest search wiki wikipedia fandom online read more free results name meaning".split())

def title_aliases(title):
    # Weak query context signal: adjacent word initials / two-letter prefixes.
    # Never used alone to match an entity or to merge topics.
    words=re.findall(r"[a-z]{3,}",title.casefold())[:30]
    return {a[:2]+b[:2] for a,b in zip(words,words[1:])}|{
        "".join(w[0] for w in words[i:i+n])
        for n in (3,4,5) for i in range(len(words)-n+1)
    }

# These are source *roles*, not truth or authority labels. A wiki can be
# wrong; a social post can be primary evidence for its own creator.
MEDIA_HOSTS=("youtube.com","youtu.be","tiktok.com","instagram.com")
ART_HOSTS=("pinterest.com","pinterest.de","pinimg.com","deviantart.com","pixiv.net","artstation.com")
GENERATED_HOSTS=("pixai.art","civitai.com","tensor.art")
MEDIA_INTENT=set("youtube youtu tiktok instagram pinterest pixiv deviantart artstation pixai civitai fanart artwork illustration illustrationen fanfiction shorts video videos clip trailer meme wallpaper wallpapers фанарт ілюстрація відео шпалери".split())
REFERENCE_WORDS=set("wiki encyclopedia documentation manual specification profile biography reference datasheet handbook character sheets dossier glossary lexikon dokumentation енциклопедія документація біографія профіль".split())

def source_role(row):
    domain=host(row["url"])
    def matches(domains):
        return any(domain==d or domain.endswith("."+d) for d in domains)
    path=unquote(urlsplit(row["url"]).path).casefold()
    title=row["title"].casefold()
    if matches(GENERATED_HOSTS) or "ai art" in title or "ai generated" in title:
        return "generated_art"
    if matches(ART_HOSTS):
        return "art_or_collection"
    if matches(MEDIA_HOSTS):
        return "media"
    if any(x in path for x in ("/category:","/special:","/tag/","/search/")):
        return "index"
    if row.get("kind")=="structured" or terms(title)&REFERENCE_WORDS or "/wiki/" in path or "/docs/" in path:
        return "reference"
    return "web"

def media_intent(query):
    return bool(terms(query)&MEDIA_INTENT) or any("site:"+d in query.casefold() for d in MEDIA_HOSTS+ART_HOSTS+GENERATED_HOSTS)

def candidate(row,q,pos,visual_intent=False):
    title=row["title"]
    text=row.get("snippet","").strip()
    if not text:
        return None
    t=terms(title)
    b=terms(text)
    url=terms(unquote(urlsplit(row["url"]).path))
    # Prefer literal spelling and substantive title context over broad
    # popularity. Alias evidence is weak and needs a separate exact token.
    direct=q&(t|b|url)
    if not direct:
        return None
    aliases=(q-direct)&title_aliases(title) if q&t else set()
    coverage=len(direct)/len(q)
    context=(t|b)-q-NOISE
    score=(3*len(q&t)+1.4*len(q&b)+.6*len(q&url)+.8*len(aliases))/len(q)
    score+=.7/(1+.18*pos)
    role=source_role(row)
    if not visual_intent:
        score+=({"reference":.9,"index":-.65,"media":-1.6,"art_or_collection":-1.7,"generated_art":-2.6}.get(role,0))
    return {"row":row,"role":role,"context":context,"title_context":t-q-NOISE,
            "body":b-q-NOISE,"numbers":set(NUM.findall(text)),
            "coverage":coverage,"effective":(len(direct)+len(aliases))/len(q),
            "score":score,"pos":pos}

def similarity(a,b):
    return len(a&b)/max(1,len(a|b))

def same_topic(a,b):
    # Similar passages can still disagree. Grouping is intentionally
    # conservative, and numeric differences must remain visible.
    if a["numbers"]!=b["numbers"]:
        return False
    return (len(a["body"]&b["body"])>=4 and similarity(a["body"],b["body"])>=.70
            or len(a["title_context"]&b["title_context"])>=2
            and similarity(a["title_context"],b["title_context"])>=.65
            and similarity(a["context"],b["context"])>=.45)

def related_context(a,b):
    # This is a conservative lexical context comparison, not entity
    # identification. It must not be used to merge unlike excerpts.
    shared=a["context"]&b["context"]
    titles=a["title_context"]&b["title_context"]
    return (len(shared)>=3 and similarity(a["context"],b["context"])>=.40
            or len(titles)>=2 and similarity(a["title_context"],b["title_context"])>=.60
            and len(a["body"]&b["body"])>=2)

# Known disambiguation wording is deliberately a veto, not a general
# language/identity classifier. Never identify entities across URLs.
DISAMBIGUATION=re.compile(r"\b(?:disambiguation|may refer to|can refer to|begriffsklärung|steht für|може означати|може позначати|неоднозначність)\b",re.I)

def same_reference_context(a,b,query):
    left,right=a["row"],b["row"]
    if {left.get("kind","snippet"),right.get("kind","snippet")}!={"snippet","structured"}:
        return False
    key=wiki_entity(left["url"])
    if not key or key!=wiki_entity(right["url"]):
        return False
    title=normalized_title(query)
    if not title or any(normalized_title(row["title"])!=title for row in (left,right)):
        return False
    return not any(DISAMBIGUATION.search(unquote(row["url"])+" "+row["title"]+" "+row["snippet"]) for row in (left,right))

def conflict(a,b):
    return bool(a["numbers"] and b["numbers"] and a["numbers"]!=b["numbers"]
                and similarity(a["body"],b["body"])>=.45)

def clip(text,n):
    if len(text)<=n:
        return text
    cut=text[:n]
    end=cut.rfind(" ")
    return (cut[:end] if end>=n*.7 else cut).rstrip()+"…"

def summarize(rows,query,limit,budget):
    q=terms(query)
    if not q:
        return {"status":"insufficient","evidence":[]}
    visual=media_intent(query)
    candidates=[c for i,r in enumerate(rows[:40]) if (c:=candidate(r,q,i,visual)) is not None]
    candidates.sort(key=lambda c:(-c["score"],c["pos"]))
    if not candidates:
        return {"status":"insufficient","evidence":[]}
    weak_roles={"generated_art","art_or_collection","media"}
    weak_omitted=0
    if not visual:
        references=[c for c in candidates if c["role"] in ("reference","web") and c["coverage"]>=.5]
        if references:
            # A factual preview from a relevant page is preferable to a
            # generated image caption. No domain-wide suppression in search.
            weak_omitted=sum(c["role"] in weak_roles for c in candidates)
            candidates=[c for c in candidates if c["role"] not in weak_roles]
    groups=[]
    for c in candidates:
        group=next((g for g in groups if same_topic(g[0],c)),None)
        if group is None:
            groups.append([c])
        else:
            group.append(c)
    best=groups[0][0]
    # An explicit multi-term query with strong context can stop after its
    # best topic. Retain competing equally plausible groups and differences.
    plausible=[g for g in groups if g[0]["effective"]>=best["effective"]-.15
               and g[0]["score"]>=best["score"]*.68]
    if len(q)==1:
        # Single-word entity names are inherently ambiguous. Retain up
        # to five distinct interpretations, including lower-ranked exact hits.
        plausible=groups[:MAX_GROUPS]
    elif not plausible:
        plausible=groups[:2]
    # Separate likely query context from distinct passages. Multiple
    # source excerpts about an explicitly qualified topic are not, on
    # their own, evidence of competing interpretations.
    conflict_pair=next(((g,h) for i,g in enumerate(plausible) for h in plausible[i+1:]
                        if conflict(g[0],h[0])),None)
    disagreement=conflict_pair is not None
    strong_context=len(q)>=2 and all(g[0]["coverage"]>=.75 and g[0]["coverage"]*len(q)>=2 for g in plausible)
    divergent=any(not related_context(g[0],h[0]) and not same_reference_context(g[0],h[0],query)
                  for i,g in enumerate(plausible) for h in plausible[i+1:])
    competing=len(plausible)>1 and divergent and not strong_context
    ambiguous=disagreement or competing
    compact_mode=not visual and not ambiguous and budget<=1600
    target=min(limit,3 if compact_mode else MAX_GROUPS)
    # Soft host diversity within equally eligible groups. Preserve distinct
    # interpretations even when hosted together; never dedup by domain alone.
    remaining=list(plausible)
    selected=[]
    domains={}
    while remaining and len(selected)<target:
        g=max(remaining,key=lambda g:(g[0]["score"]-.5*min(3,domains.get(host(g[0]["row"]["url"]),0)),-g[0]["pos"]))
        remaining.remove(g)
        selected.append(g)
        domain=host(g[0]["row"]["url"])
        domains[domain]=domains.get(domain,0)+1
    if conflict_pair and target>=2 and not all(g in selected for g in conflict_pair):
        # Preserve the strongest observed numeric contrast within the
        # bounded result count, rather than silently dropping it.
        selected=list(conflict_pair)+[g for g in selected if g not in conflict_pair]
        selected=selected[:target]
    # Budget text, not URLs. One extract per group, no fabricated synthesis.
    evidence=[]
    used=0
    per=min(420,max(100,budget//max(1,len(selected))))
    if compact_mode:
        per=min(per,{1:420,2:300,3:220}.get(len(selected),220))
    for group in selected:
        r=group[0]["row"]
        remaining=budget-used
        if remaining<80:
            break
        excerpt=clip(r["snippet"],min(per,remaining-1))
        item={"url":r["url"],"title":clip(r["title"],180),"excerpt":excerpt,"kind":r.get("kind","snippet"),"source_role":group[0]["role"]}
        # Keep a secondary URL only for nearly identical excerpts; lexical
        # overlap is not independent confirmation.
        duplicate=next((x["row"]["url"] for x in group[1:]
                        if x["row"]["url"]!=r["url"] and x["row"]["snippet"]==r["snippet"]),None)
        if duplicate:
            item["same_excerpt_url"]=duplicate
        evidence.append(item)
        used+=len(excerpt)
    leads_only=not visual and bool(evidence) and all(x["source_role"] in weak_roles|{"index"} for x in evidence)
    result={"status":"partial" if leads_only else "ambiguous" if ambiguous else "ok" if evidence else "insufficient",
            "evidence":evidence,"possible_numeric_disagreement":disagreement,
            "topics_omitted":max(0,len(plausible)-len(evidence)),"weak_sources_omitted":weak_omitted,
            "competing_contexts":competing,
            "evidence_url_count":len({wiki_entity(x["url"]) or url_key(x["url"]) or x["url"] for x in evidence})}
    if leads_only:
        result["evidence_quality"]="leads_only"
        result["next_step"]="Only media, generated artwork or index previews are available. They do not establish factual attributes. Use broader search or a relevant reference page if needed."
    return result

def execute_fast(request,params,query,category,limit,budget):
    # Internal fixed pool only; no model-provided engine selector. SearXNG
    # supports timeout_limit on the exact deployed upstream pin.
    pool=FAST_POOLS[category]
    if not set(pool)<=set(POOLS[category]):
        raise ValueError("fast_pool_not_admitted")
    start=time.monotonic()
    status,mime,raw=request("/search",dict(params,engines=",".join(pool),
                          timeout_limit=str(ENGINE_TIMEOUT)),timeout=HTTP_TIMEOUT)
    if status!=200 or mime!="application/json":
        return {"status":"unavailable","profile":"standard","error":"fast_search_response"}
    payload=json.loads(raw)
    rows,meta=normalize(payload,set(pool),category)
    if category in ("standard","wiki"):
        # Preserve structured evidence provenance; only the selected wiki
        # pool may supply infoboxes. These are not fresh page retrievals.
        for box in structured_rows(payload,category,query):
            rows.append({"title":box["title"],"url":box["url"],"snippet":box["text"][:800],"kind":"structured"})
    result=summarize(rows,query,limit,budget)
    if result["evidence"] and meta["status"]=="partial" and result["status"]=="ok":
        result["status"]="partial"
        result["next_step"]="Some sources were unavailable; use existing context or broaden only if previews are insufficient."
    if not result["evidence"] and meta["status"]=="unavailable":
        result["status"]="unavailable"
    if not result["evidence"]:
        result["next_step"]="Use search for wider coverage or retry with a more specific query."
    # Native result provenance: snippets and structured previews are not
    # independently fetched documents.
    if any(x.get("kind")=="structured" for x in result["evidence"]):
        result["structured_provenance"]="searxng_entity_reference_not_independent_fetch"
    result.update(profile="standard",lookup_mode="fast_preview",
                  search_status=meta["status"],
                  lookup_ms=round((time.monotonic()-start)*1000),
                  engines_returned=meta["engines_returned"],blocked_engines=meta["blocked_engines"],
                  search_errors=meta["errors"],engine_failures=meta["engine_failures"])
    return result

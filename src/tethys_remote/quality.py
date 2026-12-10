"""Client-side quality pass for existing Search API. No extra network or LLM.
Scores are ranking heuristics, not truth/identity probabilities.
"""
import re
import unicodedata
from collections import Counter
from urllib.parse import urlsplit,urlunsplit,unquote

TOKEN=re.compile(r"[^\W_]+(?:[.-][^\W_]+)*",re.UNICODE)
STOP=set("a an and are as at be by for from in is it of on or that the to was were what when where which who with how find search please чи що як це та і в у на з до для знайди пошук die der das ein eine und oder zu mit von für".split())
TRACKING={"fbclid","gclid","mc_cid","mc_eid","_trkparms","_trksid"}
TEXT_CATEGORIES={"standard","wiki","git","tech","science","news","packages","community"}

def terms(value):
    if not isinstance(value,str):
        return set()
    normalized=unicodedata.normalize("NFKC",value).casefold()
    out=set()
    for word in TOKEN.findall(normalized[:12000]):
        if word not in STOP:
            out.add(word)
            out.update(x for x in re.split(r"[.-]",word) if x and x not in STOP)
    return out

def url_key(value):
    if not isinstance(value,str) or not value:
        return None
    try:
        p=urlsplit(value)
        if p.scheme not in ("https","http") or not p.hostname or p.username or p.password:
            return None
        # Used only as a dedup key, never rewrite the actual returned URL.
        keep=[]
        for field in p.query.split("&"):
            key=unquote(field.split("=",1)[0]).lower()
            if key and not key.startswith("utm_") and key not in TRACKING:
                keep.append(field)
        return urlunsplit((p.scheme,p.netloc.lower(),p.path,"&".join(keep),""))
    except ValueError:
        return None

def host(value):
    try:
        return (urlsplit(value).hostname or "").removeprefix("www.")
    except (ValueError,TypeError):
        return ""

def normalized_title(value):
    return " ".join(unicodedata.normalize("NFKC",value).casefold().split()) if isinstance(value,str) else ""

def overlap(a,b):
    return len(a&b)/max(1,len(a|b))

def rerank(rows,query,limit,*,visual=False,preserve_order=False):
    """Retain original result fields and URLs. Soft diversity, never hard
    domain exclusion or title-only identity inference."""
    q=terms(query)
    candidates=[]
    seen=set()
    for position,row in enumerate(rows[:40],1):
        if not isinstance(row,dict):
            continue
        key=url_key(row.get("source_url" if visual else "url"))
        if key is None or key in seen:
            continue
        seen.add(key)
        title=terms(row.get("title",""))
        body=terms(row.get("description" if visual else "snippet",""))
        # Query terms in titles are stronger than generic page descriptions.
        title_coverage=len(q&title)/max(1,len(q))
        coverage=len(q&(title|body))/max(1,len(q))
        engines=row.get("engines",[])
        providers=len(set(x for x in engines if isinstance(x,str))) if isinstance(engines,list) else 0
        base=1/(1+0.12*(position-1))
        score=base if preserve_order else base+1.6*title_coverage+0.8*coverage+0.10*min(providers,3)
        candidates.append((score,position,host(key),title,body,row))
    selected=[]
    counts=Counter()
    while candidates and len(selected)<limit:
        def adjusted(c):
            score,pos,domain,title,body,_=c
            penalty=0 if preserve_order else min(0.7,counts[domain]*0.22)
            if not preserve_order and title and body and any(
                overlap(title,x[3])>=0.85 and overlap(body,x[4])>=0.85
                for x in selected if x[2]!=domain
            ):
                penalty+=0.30
            return score-penalty,-pos
        best=max(candidates,key=adjusted)
        candidates.remove(best)
        selected.append(best)
        counts[best[2]]+=1
    return [dict(c[-1]) for c in selected]

def compact(result,request,limit=None):
    """Keep factual data and status intact; remove redundant visual copies.
    PDF/fetch/lookup results are untouched (already budgeted by server)."""
    if not isinstance(result,dict):
        return result
    op=request.get("operation")
    if result.get("status") not in ("ok","partial","no_results"):
        return result
    count=limit if type(limit) is int and 1<=limit<=20 else request.get("max_results",10)
    if type(count) is not int or not 1<=count<=20:
        count=10
    out=dict(result)
    if op=="search" and isinstance(result.get("results"),list):
        category=request.get("category","standard")
        out["results"]=rerank(result["results"],request.get("query",""),count,
                              preserve_order=category not in TEXT_CATEGORIES)
        out["ranking"]="query_coverage_and_source_diversity" if category in TEXT_CATEGORIES else "provider_order"
    elif op=="reverse_image" and result.get("result_kind")=="visual_references":
        hint=request.get("hint","")
        candidates=result.get("matches",[])
        if request.get("providers")==["iqdb"]:
            # Generic IQDB titles repeat across different illustrations.
            # Rank actual provider similarity, not title overlap or identity.
            scored=[]
            for row in candidates[:40]:
                if not isinstance(row,dict) or not url_key(row.get("source_url")):
                    continue
                scores=[e.get("provider_similarity_percent") for e in row.get("evidence",[])
                        if isinstance(e,dict) and e.get("provider")=="iqdb"
                        and type(e.get("provider_similarity_percent")) in (int,float)
                        and 0<=e["provider_similarity_percent"]<=100]
                if scores:
                    scored.append((max(scores),row))
            seen=set()
            matches=[]
            for _,row in sorted(scored,key=lambda x:-x[0]):
                key=url_key(row.get("source_url"))
                if key not in seen:
                    matches.append(dict(row,identity_verified=False,availability_verified=False))
                    seen.add(key)
            out["matches"]=matches[:count]
            out["visual_lead_quality"]="provider_ranked_artwork_leads" if matches else "weak_or_unscored_leads"
            out["market_search_required"]=False
            out["next_step"]="Inspect artwork source links; similarity is a provider score, not verified identity."
            out["ranking"]="iqdb_provider_similarity"
            return out
        mode=request.get("mode")
        q=terms(hint)
        def duplicate(r):
            return isinstance(r,dict) and (r.get("match_type")=="duplicate" or any(isinstance(e,dict) and e.get("match_type")=="duplicate" for e in r.get("evidence",[])))
        def coverage(r):
            return len(q&terms(r.get("title","")+" "+r.get("description","")))/max(1,len(q))
        valid=[r for r in candidates[:40] if isinstance(r,dict)]
        if mode in ("duplicate","visual_similarity"):
            exact=[r for r in valid if duplicate(r)]
            # Provider duplicate label is a lead, not verified identity.
            # Prefer these leads; otherwise use hint coverage to downrank
            # visually similar but contextually unrelated results.
            if exact:
                valid=exact+[r for r in valid if not duplicate(r) and q and coverage(r)>=.5]
            elif q and any(coverage(r)>=.5 for r in valid):
                valid=[r for r in valid if coverage(r)>=.5]
        matches=rerank(valid,hint,count,visual=True,
                       preserve_order=mode=="duplicate" or not q)
        if mode in ("duplicate","visual_similarity"):
            matches.sort(key=lambda r:not duplicate(r))
        out["visual_lead_quality"]="provider_duplicate_leads" if any(duplicate(r) for r in matches) else "contextual_leads" if q and any(coverage(r)>=.5 for r in matches) else "weak_or_unscored_leads"
        out["matches"]=matches
        used={url_key(x.get("source_url")) for x in matches}
        titles={normalized_title(x.get("title")) for x in matches}
        sources=rerank(result.get("source_evidence",[]),hint,count,visual=True,
                       preserve_order=not terms(hint))
        out["source_evidence"]=[x for x in sources if url_key(x.get("source_url")) not in used][:3]
        if mode in ("duplicate","visual_similarity") and any(duplicate(r) for r in out["source_evidence"]):
            out["visual_lead_quality"]="provider_duplicate_leads"
            # Keep source references distinct from visual matches; reduce
            # unrelated visual candidates when a useful source lead exists.
            if q:
                out["matches"]=[r for r in matches if duplicate(r) or coverage(r)>=.5][:count]
            else:
                out["matches"]=matches[:min(count,2)]
        titles.update(normalized_title(x.get("title")) for x in out["source_evidence"])
        hints=[]
        for row in result.get("image_hints",[])[:20]:
            if not isinstance(row,dict):
                continue
            key=normalized_title(row.get("title"))
            if key and key not in titles:
                hints.append(row)
                titles.add(key)
        out["image_hints"]=hints[:2]
        if out["visual_lead_quality"]=="weak_or_unscored_leads":
            out["next_step"]="Treat visual matches as weak leads; avoid repeated speculative searches. Refine the hint or use a distinct provider when available."
        elif out["visual_lead_quality"]=="provider_duplicate_leads":
            out["next_step"]="Inspect the best source lead before broad text searches; a provider duplicate label is not independently verified identity."
        out["ranking"]="visual_provider_order" if not terms(hint) else "visual_reference_hint_reranking"
    return out

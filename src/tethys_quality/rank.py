"""Conservative relevance correction for normalized API rows.
Native browser uses the same engine weights/pools, not this second pass.
No authority inferred from domain; no synthetic claims or network requests.
"""
from collections import Counter
import math
import re
from urllib.parse import unquote,urlsplit
from tethys_remote.quality import terms,url_key,normalized_title
from .policy import repo_name

def host(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")

def exact_repository(url,name):
    if not name or host(url)!="github.com":
        return False
    return unquote(urlsplit(url).path).strip("/").casefold()==name.casefold()

def rank(rows,query,limit=10,*,category="standard"):
    if not isinstance(rows,list) or type(limit) is not int or not 1<=limit<=20:
        raise ValueError("invalid_ranking_input")
    q=terms(query)
    repo=repo_name(query) if category=="git" else None
    candidates=[]
    seen=set()
    for pos,row in enumerate(rows[:100]):
        if not isinstance(row,dict) or not isinstance(row.get("url"),str):
            continue
        key=url_key(row["url"])
        dedup=(key,url_key(row.get("image_url"))) if category=="image" and row.get("image_url") else key
        if not key or dedup in seen:
            continue
        seen.add(dedup)
        title=terms(row.get("title",""))
        snippet=terms(row.get("snippet",row.get("content","")))
        p=urlsplit(key)
        url_terms=terms((p.hostname or "")+" "+unquote(p.path))
        candidates.append((pos,row,title,snippet,url_terms,key))
        if len(candidates)>=40:
            break
    if category in ("image","video") or not q:
        return [dict(x[1]) for x in candidates[:limit]]
    # Within-pool IDF dampens ubiquitous query words. Bound so rare typos
    # cannot dominate all other signals.
    df=Counter(t for _,_,a,b,c,_ in candidates for t in q&(a|b|c))
    weights={t:1+min(1.0,math.log((len(candidates)+1)/(df[t]+1))) for t in q}
    total=sum(weights.values()) or 1
    def relevance(item):
        _,_,a,b,c,_=item
        return sum(weights[t]*max(1.0 if t in a else 0,0.70 if t in c else 0,0.55 if t in b else 0) for t in q)/total
    rel={x[0]:relevance(x) for x in candidates}
    # Technical model identifiers are not interchangeable: V100 != V100S.
    # This is a soft lexical correction, not a product identity assertion.
    models={t for t in q if re.fullmatch(r"[a-z]{1,6}[0-9]{2,6}[a-z0-9]*",t)}
    def exact_model(item):
        return bool(models and models<=item[2])
    def conflicting_model(item):
        return any(m not in item[2] and any(t.startswith(m) and re.fullmatch(r"[a-z]+",t[len(m):]) for t in item[2]) for m in models)
    exact_available=any(exact_model(x) for x in candidates)
    # First substantive token is an entity anchor only with corroboration
    # and additional query overlap. Correlated engines are not independent.
    anchor=next((x for x in re.findall(r"[^\W_]+",query.casefold()) if x in q),"")
    def anchored(item):
        providers=item[1].get("engines",[])
        # Mild inflection tolerance only for this guard, not model IDs or
        # general ranking. A second query term must share an exact token
        # or an alphabetic prefix of at least five characters.
        others=q-{anchor}
        evidence=item[2]|item[3]
        extra=bool(others&evidence) or any(
            x.isalpha() and y.isalpha() and min(len(x),len(y))>=5
            and (x.startswith(y) or y.startswith(x))
            for x in others for y in evidence
        )
        return (len(anchor)>=6 and anchor in item[2] and extra
                and isinstance(providers,list) and len({e for e in providers if isinstance(e,str)})>=2)
    selected=[]
    counts=Counter()
    # Strong navigational hit remains first unless a more exact model is present.
    if candidates:
        first=candidates[0]
        if (rel[first[0]]>=0.40 or anchored(first)) and not repo and not conflicting_model(first) and (not exact_available or exact_model(first)):
            selected.append(first)
            candidates.pop(0)
            counts[host(first[5])]+=1
    while candidates and len(selected)<limit:
        def score(item):
            pos,row,a,b,c,key=item
            base=1/(1+0.12*pos)
            # Original rank dominates close ties; strong exact repo is distinct.
            exact=2.5 if exact_repository(key,repo) else 0
            diversity=min(0.20,counts[host(key)]*0.08)
            model_bonus=0.35 if exact_model(item) else 0
            conflict=0.6 if exact_available and conflicting_model(item) else 0
            # Repeated doc titles on the same host may be different versions.
            # Downrank, do not delete; keep exact URL/version references.
            title=normalized_title(row.get("title",""))
            repetition=0.28 if title and any(host(x[5])==host(key) and normalized_title(x[1].get("title",""))==title for x in selected) else 0
            return exact+base+0.9*rel[pos]+model_bonus-diversity-conflict-repetition,-pos
        best=max(candidates,key=score)
        candidates.remove(best)
        selected.append(best)
        counts[host(best[5])]+=1
    return [dict(x[1]) for x in selected]

def compact_rows(rows,query,limit=10,*,category="standard",max_chars=12000):
    """Budget only display text, never truncate a URL or invent an excerpt."""
    if type(max_chars) is not int or not 1000<=max_chars<=48000:
        raise ValueError("invalid_budget")
    import json
    selected=[]
    for row in rank(rows,query,limit,category=category):
        item={k:row[k] for k in ("url","title","snippet","engines","image_url","profile","market","identity_verified","availability_verified","result_kind","playback_verified","author","length","duration","publishedDate") if k in row}
        if isinstance(item.get("title"),str):
            item["title"]=item["title"][:300]
        if isinstance(item.get("snippet"),str):
            item["snippet"]=item["snippet"][:600]
        if len(json.dumps(selected+[item],ensure_ascii=False,separators=(",",":")))>max_chars:
            # Keep source intact; one shortened excerpt attempt.
            item["snippet"]=""
            if len(json.dumps(selected+[item],ensure_ascii=False,separators=(",",":")))>max_chars:
                break
        selected.append(item)
    return selected

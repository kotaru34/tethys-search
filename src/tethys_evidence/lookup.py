"""C007 deterministic extractive evidence ranking; no network or model calls."""
from collections import Counter
import math
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from tethys_search.fetch_policy import target

MAX_SOURCES=24
MAX_SOURCE_CHARS=48000
MAX_PASSAGES=384
TOKEN=re.compile(r"[^\W_]+(?:[.-][^\W_]+)*",re.UNICODE)
NUM=re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?(?:\s*%)?(?![\w.])")
TRACKING={"fbclid","gclid","mc_cid","mc_eid"}
STOP=set("a an and are as at be by for from in is it of on or that the to was were what when where which who with how чи що як це та і в у на з до для".split())

def tokens(text):
    return [t for t in TOKEN.findall(unicodedata.normalize("NFKC",text).casefold()) if t not in STOP]

def canonical(raw,profile):
    t=target(raw,profile)
    p=urlsplit(t.url)
    # Strip only recognized tracking fields, not meaningful query parameters.
    query=urlencode([(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True,max_num_fields=100)
                     if not k.lower().startswith("utm_") and k.lower() not in TRACKING])
    return urlunsplit((p.scheme,p.netloc,p.path,query,""))

def passages(text,limit=720):
    # Keep actual contiguous excerpts; never generate or combine sentences.
    for block in re.split(r"\n\s*\n",text):
        block=" ".join(block.split())
        while block:
            if len(block)<=limit:
                yield block
                break
            minimum=limit//3
            choices=[m.end() for m in re.finditer(r"[.!?。！？](?:\s|$)",block[:limit+1]) if minimum<=m.end()<=limit]
            end=choices[-1] if choices else block.rfind(" ",minimum,limit+1)
            if end<minimum:
                end=limit
            yield block[:end].strip()
            block=block[end:].strip()

def overlap(a,b):
    return len(a&b)/max(1,len(a|b))

def lookup(query,rows,profile="standard",max_chars=2400):
    """Rows are bounded results supplied by a trusted, same-profile orchestrator.
    No source quality is inferred from arbitrary page claims."""
    if not isinstance(query,str) or not 1<=len(query)<=500:
        raise ValueError("invalid_query")
    if type(max_chars) is not int or not 300<=max_chars<=6000:
        raise ValueError("invalid_budget")
    if profile not in ("standard","private","tor") or not isinstance(rows,list) or len(rows)>MAX_SOURCES:
        raise ValueError("invalid_sources")
    q=set(tokens(query))
    if not q:
        raise ValueError("empty_query_terms")
    docs=[]
    source_rows={}
    q_order=sorted(q)
    for row in rows:
        if not isinstance(row,dict) or row.get("profile")!=profile:
            raise ValueError("source_profile_mismatch")
        raw=row.get("url")
        key=canonical(raw,profile)
        title=row.get("title","")
        text=row.get("text","")
        if not isinstance(title,str) or not isinstance(text,str) or len(title)>500 or len(text)>MAX_SOURCE_CHARS:
            raise ValueError("invalid_source_text")
        kind=row.get("kind","snippet")
        if kind not in ("snippet","document","structured"):
            raise ValueError("invalid_source_kind")
        # Select one representation per canonical URL independently of input order.
        # Prefer query-bearing evidence and a fetched document over an
        # aggregator description of the same URL. Keep deterministic ties.
        body_hits=len(q&set(tokens(text)))
        entity_title=(kind=="structured" and set(tokens(title))==q and bool(text.strip()))
        priority=(bool(body_hits or entity_title),{"snippet":0,"structured":1,"document":2}[kind],
                  body_hits,len(text),text,title,raw)
        if key not in source_rows or priority>source_rows[key][0]:
            source_rows[key]=(priority,title,text,kind)
    for key,(_,title,text,kind) in sorted(source_rows.items()):
        candidates=[]
        title_terms=set(tokens(title))
        exact_entity=(kind=="structured" and title_terms==q)
        # Cheap query-focused screening over the entire bounded document.
        # Avoid allocating the full BM25 corpus to boilerplate paragraphs.
        for p in passages(text,min(720,max_chars)):
            ts=tokens(p)
            if not ts:
                continue
            terms=Counter(ts)
            hits=q&terms.keys()
            if hits or exact_entity:
                candidates.append((len(hits),sum(min(3,terms[t]) for t in hits),p,terms))
        candidates.sort(key=lambda c:(-c[0],-c[1],c[2]))
        for _,_,p,terms in candidates[:16]:
            if len(docs)>=MAX_PASSAGES:
                break
            docs.append({"url":key,"canonical":key,"title":title,"kind":kind,
                         "text":p,"terms":terms,"title_terms":title_terms,"entity_title":exact_entity})
    if not docs:
        return {"status":"insufficient","profile":profile,"evidence":[],"evidence_chars":0,"possible_numeric_disagreement":False}
    avg=sum(sum(d["terms"].values()) for d in docs)/len(docs)
    df=Counter(t for d in docs for t in q&d["terms"].keys())
    for d in docs:
        tf=d["terms"]
        size=sum(tf.values())
        score=0.0
        for t in q_order:
            f=tf[t]
            idf=math.log(1+(len(docs)-df[t]+0.5)/(df[t]+0.5))
            score+=idf*f*2.2/(f+1.2*(0.25+0.75*size/avg))
        coverage=len(q&tf.keys())/len(q)
        d["coverage"]=coverage
        d["score"]=score+2*coverage+0.35*len(q&d["title_terms"])/len(q)
        d["match_basis"]="body_terms" if coverage else "exact_structured_entity_title"
        d["score"]*=1.08 if d["kind"]=="structured" else 1.0
    docs.sort(key=lambda d:(-d["score"],d["canonical"],d["text"]))
    selected=[]
    used=0
    # Prefer different hosts, then different URLs, then fill up to three excerpts.
    for diverse in ("host","url",None):
        for d in docs:
            if len(selected)>=3:
                break
            if (d["coverage"]==0 and not d["entity_title"]) or d in selected:
                continue
            if diverse=="host" and any(urlsplit(x["canonical"]).hostname==urlsplit(d["canonical"]).hostname for x in selected):
                continue
            if diverse=="url" and any(x["canonical"]==d["canonical"] for x in selected):
                continue
            nums=set(NUM.findall(d["text"]))
            if any(overlap(set(x["terms"]),set(d["terms"]))>=0.82 and set(NUM.findall(x["text"]))==nums for x in selected):
                continue
            if used+len(d["text"])>max_chars:
                continue
            selected.append(d)
            used+=len(d["text"])
    disagreement=False
    for i,a in enumerate(selected):
        for b in selected[i+1:]:
            na,nb=set(NUM.findall(a["text"])),set(NUM.findall(b["text"]))
            if a["canonical"]!=b["canonical"] and na and nb and na!=nb and overlap(set(a["terms"]),set(b["terms"]))>=0.45:
                disagreement=True
    result=[{"url":d["url"],"title":d["title"],"kind":d["kind"],"excerpt":d["text"],
             "score":round(d["score"],4),"query_coverage":round(d["coverage"],3),"match_basis":d["match_basis"]} for d in selected]
    return {"status":"ok" if result else "insufficient","profile":profile,"evidence":result,
            "evidence_chars":used,"possible_numeric_disagreement":disagreement}

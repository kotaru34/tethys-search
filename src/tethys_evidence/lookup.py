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

def passages(text):
    # Keep actual contiguous excerpts; never generate or combine sentences.
    for block in re.split(r"\n\s*\n",text):
        block=" ".join(block.split())
        while block:
            if len(block)<=720:
                yield block
                break
            choices=[m.end() for m in re.finditer(r"[.!?。！？](?:\s|$)",block[:721]) if m.end()>=240]
            end=choices[-1] if choices else block.rfind(" ",240,721)
            if end<240:
                end=720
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
    seen=set()
    for row in rows:
        if not isinstance(row,dict) or row.get("profile")!=profile:
            raise ValueError("source_profile_mismatch")
        raw=row.get("url")
        key=canonical(raw,profile)
        if key in seen:
            continue
        seen.add(key)
        title=row.get("title","")
        text=row.get("text","")
        if not isinstance(title,str) or not isinstance(text,str) or len(title)>500 or len(text)>MAX_SOURCE_CHARS:
            raise ValueError("invalid_source_text")
        kind=row.get("kind","snippet")
        if kind not in ("snippet","document","structured"):
            raise ValueError("invalid_source_kind")
        # Give each source a fair bounded allocation even for long documents.
        for i,p in enumerate(passages(text)):
            if i>=16 or len(docs)>=MAX_PASSAGES:
                break
            ts=tokens(p)
            if ts:
                docs.append({"url":raw,"canonical":key,"title":title,"kind":kind,
                             "text":p,"terms":Counter(ts),"title_terms":set(tokens(title))})
    if not docs:
        return {"status":"insufficient","profile":profile,"evidence":[],"possible_numeric_disagreement":False}
    avg=sum(sum(d["terms"].values()) for d in docs)/len(docs)
    df=Counter(t for d in docs for t in q&d["terms"].keys())
    for d in docs:
        tf=d["terms"]
        size=sum(tf.values())
        score=0.0
        for t in q:
            f=tf[t]
            idf=math.log(1+(len(docs)-df[t]+0.5)/(df[t]+0.5))
            score+=idf*f*2.2/(f+1.2*(0.25+0.75*size/avg))
        coverage=len(q&tf.keys())/len(q)
        d["coverage"]=coverage
        d["score"]=score+2*coverage+0.35*len(q&d["title_terms"])/len(q)
        d["score"]*=1.08 if d["kind"]=="structured" else 1.0
    docs.sort(key=lambda d:(-d["score"],d["canonical"],d["text"]))
    selected=[]
    used=0
    # Prefer different sources, then fill up to three evidence excerpts.
    for diverse in (True,False):
        for d in docs:
            if len(selected)>=3:
                break
            if d["coverage"]==0 or d in selected:
                continue
            if diverse and any(x["canonical"]==d["canonical"] for x in selected):
                continue
            if any(overlap(set(x["terms"]),set(d["terms"]))>=0.82 for x in selected):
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
             "score":round(d["score"],4),"query_coverage":round(d["coverage"],3)} for d in selected]
    return {"status":"ok" if result else "insufficient","profile":profile,"evidence":result,
            "evidence_chars":used,"possible_numeric_disagreement":disagreement}

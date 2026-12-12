"""Conservative lexical screen for the documented Bing first-word symptom.

Only weak Bing-only hits in multi-term, whitespace-delimited queries are
screened. This is a precision guard, not a relevance oracle.
"""
import re
import unicodedata
from urllib.parse import unquote,urlsplit
from tethys_remote.quality import STOP

GENERIC=frozenset(("latest","current","recent","new","date","today","up","how","guide","please","best","online","latest","актуальні","нові","сьогодні","aktuell","neue","heute"))
TOKEN=re.compile(r"[^\W_]+",re.UNICODE)

def tokens(s):
    if not isinstance(s,str):
        return set()
    return {t for t in TOKEN.findall(unicodedata.normalize("NFKC",s).casefold()[:12000])
            if len(t)>=3 and t not in STOP and t not in GENERIC and not t.isdecimal()}

def matches(q,words):
    # Conservative inflection tolerance, excluding alphanumeric identifiers.
    return {t for t in q if t in words or (t.isalpha() and len(t)>=5 and
        any(w.isalpha() and min(len(t),len(w))>=5 and
            abs(len(t)-len(w))<=3 and (t.startswith(w) or w.startswith(t)) for w in words))}

def screen(rows,query):
    q=tokens(query)
    if len(q)<3 or len(query.split())<3:
        return rows,{"weak_bing_rows":0}
    out=[]
    weak=0
    for row in rows:
        if set(row.get("engines",[]))=={"bing"}:
            url=urlsplit(row["url"])
            words=tokens(row.get("title",""))|tokens(row.get("snippet",""))|tokens(unquote(url.path))
            if len(matches(q,words))<2:
                weak+=1
                continue
        out.append(row)
    return out,{"weak_bing_rows":weak}

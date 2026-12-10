"""Turn visual references into optional ordinary market search suggestions.
No second LLM, extra upload, brand inference or automatic external query.
"""
from collections import defaultdict
import re
from urllib.parse import urlsplit
from tethys_remote.quality import terms
from .policy import MARKETS
from .measure import public_reference

NOISE=set("amazon ebay kleinanzeigen aliexpress ozon wildberries pinterest shop shopping buy kaufen продаж купить товар магазин цена price wholesale sale images image picture photo online original new".split())

def suggestions(hint,references,markets=("amazon_de","ebay_de","aliexpress")):
    if not isinstance(hint,str) or len(hint)>500 or not isinstance(references,list) or not isinstance(markets,(list,tuple)) or not 1<=len(markets)<=5 or any(m not in MARKETS for m in markets):
        raise ValueError("invalid_visual_suggestion")
    primary=" ".join(hint.split())[:220]
    words=terms(primary)-NOISE
    if not words:
        return {"status":"insufficient","queries":[],"identity_verified":False}
    queries=[{"query":primary,"basis":"explicit_visible_description","markets":list(dict.fromkeys(markets))}]
    support=defaultdict(set)
    for row in references[:40]:
        if not isinstance(row,dict):
            continue
        url=public_reference(row.get("source_url"))
        if not url:
            continue
        domain=(urlsplit(url).hostname or "").removeprefix("www.")
        title=terms(row.get("title",""))-NOISE
        if len(words&title)<min(2,len(words)):
            continue
        for word in title-words:
            if len(word)>=3 and len(word)<=32 and not word.isdecimal():
                support[word].add(domain)
    # Use only corroborated descriptor candidates. Still unverified:
    # agreement between domains is not proof of product identity.
    extra=sorted((w for w,domains in support.items() if len(domains)>=2),
                 key=lambda w:(-len(support[w]),w))[:3]
    if extra:
        query=primary+" "+" ".join(extra)
        if len(query)<=300:
            queries.append({"query":query,"basis":"provider_title_consensus_unverified","markets":list(dict.fromkeys(markets))})
    return {"status":"ok","queries":queries,"identity_verified":False,"availability_verified":False}

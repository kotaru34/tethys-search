"""One native SearXNG trial policy shared by browser and candidate API.
No live settings change; only public Standard probes may use this policy.
"""
import re
import unicodedata

WEB=("duckduckgo","seznam","yahoo","google cse")
POOLS={
    "standard":WEB+("wikipedia","wikidata"),
    "wiki":("wikipedia","wikidata"),
    "git":("github",),
    "tech":WEB+("github","stackoverflow","arch linux wiki"),
    "image":("bing images","google cse images"),
    "video":("youtube",),
}
# Q15 guest-observed working providers only. Keep the existing six
# category pools byte-for-byte; extensions are opt-in, not added fan-out.
EXTENDED_POOLS={"science":("crossref",),
                "news":("bing news",),
                "packages":("npm","crates.io","docker hub","packagist"),
                "community":("hackernews","stackoverflow")}
SEARCH_POOLS=POOLS|EXTENDED_POOLS
NATIVE={"standard":"general","wiki":"wiki","git":"repos","tech":"it","image":"images","video":"videos"}
# Explicit opt-in; disabled-by-default remains loaded for controlled probes.
VIDEO_EXPERIMENTS=("google videos","qwant videos","bing videos","duckduckgo videos","dailymotion","vimeo","sepiasearch","wikicommons.videos","mediathekviewweb")
EXPERIMENTS=("google","fynd","mwmbl","bing","brave",
             "duckduckgo images","duckduckgo web",*VIDEO_EXPERIMENTS)
EXTRA=("tineye","arxiv","openstreetmap","bing news","duckduckgo news")
ALL_ENGINES=tuple(dict.fromkeys((*[e for p in POOLS.values() for e in p],*EXPERIMENTS,*EXTRA)))
LANGUAGES=("auto","all","en","en-US","en-GB","de","de-DE","de-AT","uk","pl","cs","fr","es","it","ja","ru")
MARKETS={"aliexpress":"aliexpress.com","amazon_de":"amazon.de","ebay_de":"ebay.de","ebay_com":"ebay.com","kleinanzeigen":"kleinanzeigen.de"}
REPO=re.compile(r"(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/?\Z")

def repo_name(query):
    if not isinstance(query,str):
        return None
    match=REPO.fullmatch(query.strip())
    if not match:
        return None
    owner,name=match.groups()
    if owner in (".","..") or name in (".",".."):
        return None
    return owner+"/"+name

def language(value):
    if not isinstance(value,str):
        raise ValueError("invalid_language")
    by_case={x.casefold():x for x in LANGUAGES}
    # Ukrainian locale uses the language code in the pinned engines.
    if value.casefold()=="uk-ua":
        return "uk"
    if value.casefold() not in by_case:
        raise ValueError("invalid_language")
    return by_case[value.casefold()]

def query_text(query):
    if not isinstance(query,str) or not 1<=len(query)<=500:
        raise ValueError("invalid_query")
    q=unicodedata.normalize("NFKC",query).strip()
    if not q or len(q)>500 or any(unicodedata.category(x).startswith("C") for x in q) or "!" in q or any(t.startswith((":","#")) for t in q.split()):
        raise ValueError("invalid_query")
    return q

def fields(query,category,lang="auto",market=None):
    if category not in SEARCH_POOLS:
        raise ValueError("invalid_category")
    q=query_text(query)
    engines=SEARCH_POOLS[category]
    if market is not None:
        if category!="standard" or market not in MARKETS:
            raise ValueError("invalid_market")
        engines=WEB
        q="site:"+MARKETS[market]+" "+q
    if category=="git" and (name:=repo_name(q)):
        q="repo:"+name
    return {"q":q,"format":"json","language":language(lang),"engines":",".join(engines),"safesearch":"1"}

def engine_overrides():
    # Upstream score multiplies weights for merged results. Keep weights
    # conservative, especially DDG/Yahoo overlap. Don't zero weights.
    rows={}
    def setrow(name,**kw):
        rows.setdefault(name,{"name":name}).update(kw)
    for name in ALL_ENGINES:
        setrow(name,disabled=name in EXPERIMENTS or name=="tineye",inactive=False)
    for name,weight in zip(WEB,(1.0,1.0,0.65,0.85)):
        setrow(name,weight=weight,categories=["general","web","it"])
    for name in ("wikipedia","wikidata"):
        setrow(name,categories=["general","wiki"],display_type=["infobox","list"],weight=1.0)
    setrow("wikidata",timeout=8.0)
    setrow("github",categories=["it","repos"])
    setrow("google",weight=1.0,categories=["general","web","it"])
    setrow("google cse",weight=0.85,categories=["general","web","it"])
    setrow("google cse images",categories=["images"],weight=1.0)
    for name in VIDEO_EXPERIMENTS:
        setrow(name,categories=["videos"])
    setrow("fynd",weight=0.65,categories=["general","web","it"])
    setrow("mwmbl",weight=0.55,categories=["general","web","it"])
    # Media health is independent of Bing Web.
    setrow("bing",weight=0.35,categories=["general","web","it"])
    return list(rows.values())

def trial_settings(secret):
    """JSON is valid YAML. Explicit trial allowlist, no production promotion.
    Listener bound to loopback inside disposable container; no host ports.
    """
    if not isinstance(secret,str) or not re.fullmatch(r"[a-f0-9]{64}",secret):
        raise ValueError("invalid_trial_secret")
    return {
        "use_default_settings":{"engines":{"keep_only":list(ALL_ENGINES)}},
        "general":{"instance_name":"Tethys Search Quality Trial","debug":False,
                   "contact_url":"https://github.com/kotaru34/tethys-search/issues"},
        "search":{"formats":["html","json"],"default_lang":"auto","safe_search":1,
                  "autocomplete":"","favicon_resolver":""},
        "server":{"secret_key":secret,"bind_address":"127.0.0.1","port":8080,
                  "limiter":False,"public_instance":False,"image_proxy":False,"method":"POST"},
        "ui":{"default_theme":"simple","query_in_title":False,"center_alignment":True,
              "theme_args":{"simple_style":"black"}},
        "preferences":{"lock":["image_proxy","favicon_resolver","autocomplete","method","query_in_title"]},
        # Qwant Videos references a named HTTP client originally created by
        # Qwant Web. Define it explicitly with inherited Standard defaults.
        # Upstream recursive merge does not replace a scalar with an empty map.
        "outgoing":{"networks":{"qwant":{}}},
        "valkey":{"url":None},
        "categories_as_tabs":dict.fromkeys(("general","images","videos","wiki","it","repos","news","map","science")),
        "engines":engine_overrides(),
    }

def production_settings(video_engines=()):
    """Only candidate Standard app settings; keep compose env secret,
    container listen defaults, network and ingress unchanged. No I/O.
    """
    if not isinstance(video_engines,(list,tuple)) or len(video_engines)>2 or len(set(video_engines))!=len(video_engines) or any(e not in VIDEO_EXPERIMENTS for e in video_engines):
        raise ValueError("invalid_video_pool")
    cfg=trial_settings("a"*64)
    for row in cfg["engines"]:
        if row["name"] in video_engines:
            row["disabled"]=False
    cfg["general"]["instance_name"]="Tethys Search"
    for key in ("secret_key","bind_address","port"):
        del cfg["server"][key]
    return cfg

def extended_production_settings(video_engines=()):
    cfg=production_settings(video_engines)
    rows={r["name"]:r for r in cfg["engines"]}
    # Disabled engines remain explicitly disabled, not retried on refusal.
    for name in ("arxiv","duckduckgo news"):
        rows[name]["disabled"]=True
    for cat,pool in EXTENDED_POOLS.items():
        for name in pool:
            row=rows.setdefault(name,{"name":name})
            row.update(disabled=False,inactive=False,timeout=3.0 if cat=="science" else 4.0,
                       categories=["it","q&a","community"] if name=="stackoverflow" else [cat])
        cfg["categories_as_tabs"][cat]=None
    cfg["engines"]=list(rows.values())
    cfg["use_default_settings"]["engines"]["keep_only"]=list(rows)
    return cfg

def family_visual_settings(video_engines=()):
    # Pinned simple/base.html renders brand.custom.links in the native footer.
    # Optional variant is applied only alongside reviewed family ingress.
    cfg=extended_production_settings(video_engines)
    cfg["brand"]={"custom":{"links":{"Reverse image search":"/reverse-image"}}}
    return cfg

def extended_memberships(config):
    rows={r["name"]:r for r in config["engines"] if isinstance(r,dict) and isinstance(r.get("name"),str)}
    return {cat:sorted(n for n,r in rows.items() if r.get("enabled") is True and cat in r.get("categories",[]))
            for cat in EXTENDED_POOLS}

def installed_video_pool(config):
    """The trusted operator reads the existing generated Standard YAML/JSON.
    Do not derive provider admission from model arguments or arbitrary cookies.
    """
    if not isinstance(config,dict) or not isinstance(config.get("engines"),list):
        raise ValueError("invalid_installed_settings")
    extras=[r["name"] for r in config["engines"] if isinstance(r,dict)
            and r.get("name") in VIDEO_EXPERIMENTS and r.get("disabled") is False]
    # Compare exactly the generated configuration, so the operator does not
    # accidentally adopt a hand-edited/unreviewed pool.
    if config not in (production_settings(extras),extended_production_settings(extras),family_visual_settings(extras)):
        raise ValueError("invalid_installed_settings")
    return POOLS["video"]+tuple(extras)

def installed_extended_pool(config,category):
    if category not in EXTENDED_POOLS:
        raise ValueError("invalid_category")
    extras=installed_video_pool(config)[1:]
    if config not in (extended_production_settings(extras),family_visual_settings(extras)):
        raise ValueError("extended_settings_not_admitted")
    return EXTENDED_POOLS[category]

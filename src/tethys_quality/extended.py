"""Q11 additional categories: disposable candidate only, not current API.
Use existing native engines, no API keys or extra services.
"""
from .policy import trial_settings,POOLS
from .measure import assess
import time

# Separate semantic categories without increasing Standard/Tech fan-out.
EXTENDED={
    "science":("arxiv","crossref","pubmed"),
    "news":("duckduckgo news","bing news"),
    "packages":("npm","crates.io","docker hub"),
    "community":("hackernews","stackoverflow"),
}
OPTIONAL={
    "science":("semantic scholar","openalex"),
    "news":("google news","wikinews"),
    "packages":("pypi","packagist"),
    "community":("lobste.rs",),
}
# One fixed topical query per provider, two multilingual/technical
# cases per category. Domain targets are navigation proxies, not recall.
CASES={
    "science":(
        ("science_network","BGP route leak detection","science","en",("arxiv.org","doi.org","ieeexplore.ieee.org"),()),
        ("science_biomed","randomized controlled trial sleep restriction cognitive performance","science","en",("pubmed.ncbi.nlm.nih.gov","ncbi.nlm.nih.gov","doi.org"),())),
    "news":(
        ("news_de","Bundesnetzagentur Glasfaser Ausbau","news","de",(),()),
        ("news_uk","Україна відновлення енергетичної інфраструктури","news","uk",(),())),
    "packages":(
        ("package_python","pydantic","packages","en",("pypi.org","github.com"),("pydantic",)),
        ("package_rust","tokio","packages","en",("crates.io","github.com","docs.rs"),("tokio",))),
    "community":(
        ("community_tech","Proxmox ZFS storage performance","community","en",(),()),
        ("community_software","FreeBSD networking","community","en",(),())),
}
PROBE_CASE={
    "pubmed":CASES["science"][1],"pypi":CASES["packages"][0],"npm":("npm","express","packages","en",("npmjs.com",),("express",)),
    "docker hub":("docker","nginx","packages","en",("hub.docker.com",),("nginx",)),
    "packagist":("php","symfony console","packages","en",("packagist.org",),("symfony",)),
}

def settings(secret):
    cfg=trial_settings(secret)
    rows={r["name"]:r for r in cfg["engines"]}
    # Match accepted video selection for comparable browser behavior.
    rows["sepiasearch"]["disabled"]=False
    for cat,pool in EXTENDED.items():
        for name in (*pool,*OPTIONAL[cat]):
            row=rows.setdefault(name,{"name":name})
            row["disabled"]=name not in pool
            row["inactive"]=False
            row["timeout"]=8.0 if name in ("crossref","pubmed","arxiv") else 5.0
            # Keep Stack Overflow's accepted Tech category as well.
            row["categories"]=["it","q&a","community"] if name=="stackoverflow" else [cat]
        cfg["categories_as_tabs"][cat]=None
    cfg["engines"]=list(rows.values())
    cfg["use_default_settings"]["engines"]["keep_only"]=list(rows)
    return cfg

def memberships(config):
    rows={e["name"]:e for e in config["engines"] if isinstance(e,dict) and isinstance(e.get("name"),str)}
    active={n for n,e in rows.items() if e.get("enabled") is True}
    pools={cat:sorted(n for n in active if cat in rows[n].get("categories",[])) for cat in EXTENDED}
    return {"loaded":sorted(rows),"active":len(active),"pools":pools,
            "parity":all(set(pools[cat])==set(pool) for cat,pool in EXTENDED.items())}

def probe(request,loaded):
    out={"providers":{},"categories":{}}
    blocked=set()
    for cat,pool in EXTENDED.items():
        for name in (*pool,*OPTIONAL[cat]):
            if name not in loaded:
                out["providers"][name]={"status":"not_loaded"}
                continue
            case=PROBE_CASE.get(name,CASES[cat][1] if name=="crates.io" else CASES[cat][0])
            r=assess(request,case,(name,),candidate=False)
            out["providers"][name]=r
            blocked.update(r.get("blocked_engines",[]))
            time.sleep(0.5)
        for case in CASES[cat]:
            r=assess(request,case,tuple(e for e in pool if e in loaded and e not in blocked),candidate=False)
            out["categories"][case[0]]=r
            blocked.update(r.get("blocked_engines",[]))
    # No native Reddit engine at the pin. A web search scoped to the
    # actual community is a reference discovery path, not a Reddit API.
    case=("reddit_references","site:reddit.com/r/freebsd FreeBSD network routing","community","en",("reddit.com",),())
    out["reddit_web_references"]=assess(request,case,tuple(e for e in ("google cse","duckduckgo") if e in loaded and e not in blocked),candidate=False)
    out["blocked"]=sorted(blocked)
    out["status"]="review_required"
    return out

#!/usr/bin/env python3
"""Read-only Standard core evaluation. Fixed public queries, no provider retries,
no config edits, no third-party metasearch instances and no extra model.
Run on Search VM. The existing core may update its normal engine cache.
"""
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
sys.path.insert(0,str(ROOT/"tests"))
from smoke_searxng import request
from tethys_remote.quality import rerank,url_key

# Pinned upstream engine names, including disabled-by-default candidates.
ENGINE_CANDIDATES=("google","google cse","bing","duckduckgo","duckduckgo web",
                   "brave","seznam","yahoo","mwmbl","fynd")
# Fixed independent navigation targets, NOT manually judged relevance labels.
CASES=(
    ("linux_bgp","FRRouting BGP configuration documentation","en",("docs.frrouting.org",)),
    ("pve_storage","Proxmox VE ZFS storage documentation","en",("pve.proxmox.com",)),
    ("github","SearXNG searxng GitHub","en",("github.com",)),
    ("de_network","Bundesnetzagentur Breitbandmessung Nachweisverfahren Festnetz","de",("bundesnetzagentur.de","breitbandmessung.de")),
    ("ua_energy","Львівобленерго передати показники лічильника","uk",("loe.lviv.ua",)),
    ("hardware","NVIDIA Tesla V100 PCIe 32 GB datasheet","en",("nvidia.com",)),
)
POOLS={
    "standard":("duckduckgo","brave","bing","wikipedia","wikidata"),
    "git":("github",),
    "tech":("github","stackoverflow","arch linux wiki"),
    "wiki":("wikipedia","wikidata"),
    "image":("bing images","duckduckgo images"),
    "video":("youtube","bing videos","duckduckgo videos"),
}
MEDIA=(("image","Nalgene wide mouth water bottle","en"),("video","FRRouting BGP tutorial","en"))
BLOCK_CLASSES=("captcha","too many requests","access denied","blocked","rate limit","429","403","suspended")

def config():
    status,mime,raw=request("/config",timeout=10)
    if status!=200 or mime!="application/json":
        raise ValueError("config_response")
    payload=json.loads(raw)
    if not isinstance(payload.get("engines"),list):
        raise ValueError("config_schema")
    return payload

def provenance(hit):
    engines=hit.get("engines",[])
    names={x for x in engines[:32] if isinstance(x,str)} if isinstance(engines,list) else set()
    if isinstance(hit.get("engine"),str):
        names.add(hit["engine"])
    return names

def normalize(payload,allowed):
    rows=[]
    for hit in payload.get("results",[])[:100]:
        if not isinstance(hit,dict):
            continue
        names=provenance(hit)
        url=hit.get("url")
        if not names or not names<=allowed or not url_key(url):
            continue
        title=hit.get("title")
        if not isinstance(title,str) or not title.strip():
            continue
        content=hit.get("content")
        rows.append({"url":url,"title":title[:300],"snippet":content[:800] if isinstance(content,str) else "",
                     "engines":sorted(names)})
    return rows

def error_classes(payload):
    classes=set()
    errors=payload.get("unresponsive_engines")
    if not isinstance(errors,list):
        return ["unknown"]
    for row in errors[:40]:
        if not isinstance(row,(list,tuple)) or len(row)<2 or not isinstance(row[1],str):
            classes.add("unknown")
            continue
        s=row[1].casefold()
        if any(x in s for x in BLOCK_CLASSES):
            classes.add("blocked_or_rate_limited")
        elif "timeout" in s:
            classes.add("timeout")
        elif "network" in s or "connection" in s:
            classes.add("network")
        else:
            classes.add("provider_error")
    return sorted(classes)

def blocked_engines(payload,allowed):
    errors=payload.get("unresponsive_engines",[])
    if not isinstance(errors,list):
        return []
    return sorted({row[0] for row in errors[:40] if isinstance(row,(list,tuple)) and len(row)>=2
                   and isinstance(row[0],str) and row[0] in allowed and isinstance(row[1],str)
                   and any(x in row[1].casefold() for x in BLOCK_CLASSES)})

def rank_of(rows,domains):
    for i,row in enumerate(rows[:10],1):
        try:
            host=urlsplit(row["url"]).hostname or ""
        except (ValueError,TypeError):
            continue
        if any(host==d or host.endswith("."+d) for d in domains):
            return i
    return None

def measure(q,language,engines,domains=(),media=False):
    if not engines:
        return {"status":"unavailable","errors":["no_loaded_engines"],"results":0,"elapsed_ms":0,"requested_engines":[]}
    started=time.monotonic()
    report={"requested_engines":list(engines)}
    try:
        status,mime,raw=request("/search",{"q":q,"format":"json","language":language,
                              "engines":",".join(engines),"safesearch":"1"},timeout=25)
        if status!=200 or mime!="application/json":
            raise ValueError("search_response")
        payload=json.loads(raw)
        if not isinstance(payload,dict) or not isinstance(payload.get("results"),list):
            raise ValueError("search_schema")
        rows=normalize(payload,set(engines))
        errors=error_classes(payload)
        # Match the currently deployed maximum of 20 candidates.
        base=rows[:20]
        ranked=rerank(base,q,10,preserve_order=media)
        report.update(status="partial" if rows and errors else "ok" if rows else "unavailable" if errors else "no_results",
                      results=len(rows),errors=errors,blocked_engines=blocked_engines(payload,set(engines)),engines_returned=sorted({e for x in rows for e in x["engines"]}),
                      unique_hosts_top5=len({urlsplit(x["url"]).hostname for x in ranked[:5]}),
                      baseline_target_rank=rank_of(base,domains),reranked_target_rank=rank_of(ranked,domains),
                      top5=[{"title":x["title"],"host":urlsplit(x["url"]).hostname,"engines":x["engines"]} for x in ranked[:5]],
                      baseline_top5=[{"title":x["title"],"host":urlsplit(x["url"]).hostname} for x in base[:5]],
                      baseline_bytes=len(json.dumps(base[:5],ensure_ascii=False).encode()),
                      ranked_bytes=len(json.dumps(ranked[:5],ensure_ascii=False).encode()))
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        report.update(status="unavailable",errors=["local_request_failed"],results=0)
    report["elapsed_ms"]=round((time.monotonic()-started)*1000)
    return report

def main():
    report={"checkpoint":"search-quality-batch","scope":"local Standard core, fixed public queries","engines":{},"queries":{}}
    try:
        cfg=config()
        names={x["name"]:x for x in cfg["engines"] if isinstance(x,dict) and isinstance(x.get("name"),str)}
        report["version"]=cfg.get("version")
        for name in sorted(set(ENGINE_CANDIDATES)|{e for pool in POOLS.values() for e in pool}):
            x=names.get(name)
            report["engines"][name]={"loaded":x is not None,"enabled_by_default":x.get("enabled") if x else None}
        # Explicit engine selector can select a loaded disabled engine.
        # One probe per engine; challenge/rate-limit is an outcome, not a retry.
        q=CASES[0]
        for engine in ENGINE_CANDIDATES:
            if engine in names:
                report["engines"][engine]["probe"]=measure(q[1],q[2],(engine,),q[3])
                time.sleep(0.5)
        blocked={name for name,entry in report["engines"].items() if "blocked_or_rate_limited" in entry.get("probe",{}).get("errors",[])}
        report["blocked_excluded_from_composite_probes"]=sorted(blocked)
        # Candidate composition is compared on the same public queries.
        # Only add engines that actually returned attributed results; two
        # at most, with preference for Google index and other broad indexes.
        additions=[e for e in ("google","google cse","duckduckgo web","seznam","yahoo","mwmbl","fynd")
                   if report["engines"].get(e,{}).get("probe",{}).get("results",0)>0 and e not in blocked][:2]
        report["candidate_additions"]=additions
        for label,query,language,domains in CASES:
            engines=tuple(e for e in POOLS["standard"] if e in names and e not in blocked)
            report["queries"][label]=measure(query,language,engines,domains)
            blocked.update(report["queries"][label].get("blocked_engines",[]))
            eligible=tuple(e for e in additions if e not in blocked)
            remaining=tuple(e for e in engines if e not in blocked)
            if eligible:
                report["queries"][label+"_candidate"]=measure(query,language,remaining+eligible,domains)
                blocked.update(report["queries"][label+"_candidate"].get("blocked_engines",[]))
            time.sleep(0.5)
        for category,query,language in MEDIA:
            engines=tuple(e for e in POOLS[category] if e in names and e not in blocked)
            report["queries"][category]=measure(query,language,engines,media=True)
        for category,query,domains in (("tech",CASES[0][1],CASES[0][3]),("git",CASES[2][1],CASES[2][3]),("wiki","FreeBSD",("wikipedia.org",))):
            engines=tuple(e for e in POOLS[category] if e in names and e not in blocked)
            report["queries"][category]=measure(query,"en",engines,domains)
        report["blocked_by_end"]=sorted(blocked)
        report["status"]="batch_completed"
    except (OSError,ValueError,TypeError,KeyError,RecursionError):
        report["status"]="batch_failed"
    print(json.dumps(report,ensure_ascii=False,sort_keys=True),flush=True)
    return 0 if report["status"]=="batch_completed" else 1

if __name__=="__main__":
    sys.exit(main())

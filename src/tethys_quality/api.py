"""Candidate API functions sharing the native trial policy and existing lookup.
The caller supplies the approved Standard request transport. Not a new daemon.
"""
import json
from .policy import fields,POOLS,WEB,SEARCH_POOLS
from .measure import normalize,public_reference
from .rank import compact_rows,rank
from tethys_evidence.lookup import lookup
from tethys_evidence.lookup_ingest import structured_rows,wiki_entity

def execute(request,args,*,fetch_document=None,video_engines=None):
    if not isinstance(args,dict) or args.get("operation") not in ("search","quick_lookup"):
        return {"status":"invalid_request","error":"invalid_operation"}
    profile=args.get("profile","standard")
    if profile not in ("standard","private","tor"):
        return {"status":"invalid_request","error":"invalid_profile"}
    if profile!="standard":
        return {"status":"blocked","profile":profile,"error":"profile_not_admitted"}
    op=args["operation"]
    common={"operation","profile","query","category","language","max_results","max_chars"}
    if not set(args)<=common|({"market","video_scope"} if op=="search" else {"fetch_top"}):
        return {"status":"invalid_request","error":"unexpected_fields"}
    try:
        q=args["query"]
        category=args.get("category","standard")
        market=args.get("market")
        limit=args.get("max_results",10)
        budget=args.get("max_chars",12000 if op=="search" else 1100 if args.get("fetch_top",0)==0 else 2400)
        fetch_top=args.get("fetch_top",0)
        if type(limit) is not int or not 1<=limit<=20:
            raise ValueError("invalid_limit")
        if type(budget) is not int or not (1000<=budget<=48000 if op=="search" else 300<=budget<=6000):
            raise ValueError("invalid_budget")
        if type(fetch_top) is not int or not 0<=fetch_top<=2 or fetch_top and fetch_document is None:
            raise ValueError("fetch_not_available")
        if op=="quick_lookup" and category not in ("standard","wiki","git","tech"):
            raise ValueError("invalid_lookup_category")
        params=fields(q,category,args.get("language","auto"),market)
        scope=args.get("video_scope","all")
        if scope not in ("all","youtube","federated") or "video_scope" in args and category!="video":
            raise ValueError("invalid_video_scope")
        selected_video=None
        if category=="video" and video_engines is not None:
            from .policy import VIDEO_EXPERIMENTS
            if not isinstance(video_engines,tuple) or not 1<=len(video_engines)<=3 or video_engines[0]!="youtube" or len(set(video_engines))!=len(video_engines) or any(e not in VIDEO_EXPERIMENTS for e in video_engines[1:]):
                raise ValueError("invalid_video_pool")
            selected_video=video_engines
        if category=="video":
            selected_video=selected_video or POOLS["video"]
            if scope=="youtube":
                selected_video=tuple(e for e in selected_video if e=="youtube")
            elif scope=="federated":
                selected_video=tuple(e for e in selected_video if e=="sepiasearch")
            if not selected_video:
                return {"status":"unsupported","profile":"standard","error":"video_scope_unavailable"}
            params["engines"]=",".join(selected_video)
    except (ValueError,TypeError,KeyError):
        return {"status":"invalid_request","error":"invalid_search_arguments"}
    try:
        if op=="quick_lookup" and fetch_top==0:
            from .quick import execute_fast
            return execute_fast(request,params,q,category,limit,budget)
        status,mime,raw=request("/search",params,timeout=25)
        if status!=200 or mime!="application/json":
            raise ValueError("search_response")
        payload=json.loads(raw)
        allowed=set(selected_video if category=="video" else WEB if market else SEARCH_POOLS[category])
        rows,meta=normalize(payload,allowed,category,market)
        if op=="search":
            weak=0
            if category=="video":
                from .video import youtube,within_site,requested_site,relevance
                site=requested_site(q)
                if scope=="youtube":
                    rows=[r for r in rows if youtube(r["url"])]
                if site:
                    rows=[r for r in rows if within_site(r["url"],site)]
                # Prefer actual topical metadata; do not pad results with
                # unrelated federated clips simply to meet a requested count.
                strong=[r for r in rows if relevance(r,q)>=0.5]
                weak=len(rows)-len(strong)
                if strong:
                    rows=strong
                else:
                    rows=[r for r in rows if relevance(r,q)>0]
                rows=sorted(rows,key=lambda r:relevance(r,q),reverse=True)
            results=compact_rows(rows,q,limit,category=category,max_chars=budget)
            result=meta|{"profile":"standard","category":category,"language":params["language"],"results":results,
                         "ranking":"shared_q10",
                         "candidate_count":len(rows),"returned_count":len(results)}
            if rows and not results:
                result["status"]="insufficient"
            if category=="video":
                from .video import needs_page_discovery,page_references,requested_site,within_site
                site=requested_site(q)
                if site:
                    result["results"]=[r for r in results if within_site(r["url"],site)]
                    result["returned_count"]=len(result["results"])
                # Only when the dedicated result set is weak. No fallback
                # across profiles, no automatic fetch or playback.
                result.update(video_scope=scope,weak_video_rows=weak)
                if scope=="all" and needs_page_discovery(rows,q) and not meta.get("blocked_engines") and budget>=2000:
                    refs=page_references(request,q,params["language"],min(5,limit))
                    used={r["url"] for r in result["results"]}
                    refs=[r for r in refs if r["url"] not in used]
                    # Respect the overall character budget, not just per-list.
                    while refs and len(json.dumps(result["results"]+refs,ensure_ascii=False,separators=(",",":")))>budget:
                        refs.pop()
                    result["video_page_references"]=refs
                    if refs and not result["results"]:
                        result["status"]="partial"
                if not result["results"] and not result.get("video_page_references") and result["status"]=="ok":
                    result["status"]="insufficient"
            if market:
                result.update(market=market,result_kind="market_references",identity_verified=False,availability_verified=False)
            return result
        candidates=rank(rows,q,min(12,limit),category=category)
        sources=[{"profile":"standard","url":r["url"],"title":r["title"],"kind":"snippet","text":r["snippet"]}
                 for r in candidates if r["snippet"]]
        boxes=structured_rows(payload,category,q)
        sources+=boxes
        targets={r["url"]:r for r in candidates}
        for r in boxes:
            targets.setdefault(r["url"],r)
        order=list(targets.values())
        if category=="wiki":
            order.sort(key=lambda r:wiki_entity(r["url"]) is None)
        fetched=0
        for row in order[:fetch_top]:
            try:
                doc=fetch_document(row["url"])
                final=public_reference(doc.get("url")) if isinstance(doc,dict) else None
                if final and doc.get("status")=="ok" and doc.get("profile")=="standard" and isinstance(doc.get("markdown"),str) and doc["markdown"].strip():
                    sources.append({"profile":"standard","url":final,"title":str(doc.get("title") or row["title"])[:500],"kind":"document","text":doc["markdown"][:16000]})
                    fetched+=1
            except (OSError,ValueError,RuntimeError,TypeError):
                continue
        result=lookup(q,sources,max_chars=budget)
        return result|{"language":params["language"],"search_sources":len(targets),"structured_sources":len(boxes),
                       "snippet_sources":len([r for r in sources if r["kind"]=="snippet"]),
                       "structured_provenance":"searxng_entity_reference_not_independent_fetch",
                       "fetched_documents":fetched,"search_status":meta["status"],
                       "engine_failures":meta["engine_failures"],"blocked_engines":meta["blocked_engines"],
                       "search_errors":meta["errors"],"engines_returned":meta["engines_returned"]}
    except (OSError,ValueError,KeyError,TypeError,RuntimeError,RecursionError,AttributeError):
        return {"status":"unavailable","profile":"standard","error":"search_backend_failed"}

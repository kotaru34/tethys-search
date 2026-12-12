# Executed alongside the generated native tool by product_check.py.
import secrets
async def native_smoke():
    tool=Tools()
    ctx={"__user__":{"id":"fixture-"+secrets.token_hex(8)},"__metadata__":{"chat_id":"owui-profile-smoke"}}
    checks={}
    probes={}
    async def probe(label,op,**args):
        start=time.monotonic()
        result=json.loads(await tool.search_web(op,**args,**ctx))
        hits=result.get("results",[])
        probes[label]={"status":result.get("status"),"elapsed_ms":round((time.monotonic()-start)*1000),
                       "results":len(hits) if isinstance(hits,list) else 0}
        return result
    for role in ("private","tor"):
        label=role+"_search"
        r=await probe(label,"search",profile=role,category="wiki",query="FreeBSD",language="en",max_results=3)
        hits=r.get("results",[])
        checks[label]=(r.get("profile")==role and r.get("status") in ("ok","partial") and
                       isinstance(hits,list) and 1<=len(hits)<=3 and
                       all(isinstance(x,dict) and x.get("profile")==role for x in hits) and
                       any("wikipedia" in x.get("engines",[]) for x in hits))
        if not checks[label]:
            return {"status":"owui_smoke_failed","checks":checks,"probes":probes}
        label=role+"_pdf_denied"
        r=await probe(label,"pdf",profile=role)
        checks[label]=r.get("status")=="blocked" and r.get("profile")==role
        label=role+"_media_denied"
        r=await probe(label,"search",profile=role,category="image",query="fixture")
        checks[label]=r.get("status")=="unsupported" and r.get("profile")==role
    return {"status":"owui_client_ready" if all(checks.values()) else "owui_smoke_failed","checks":checks,"probes":probes}

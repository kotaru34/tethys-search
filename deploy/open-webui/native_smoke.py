# Appended only to the in-container smoke process; not the imported tool.
import secrets

def lookup_smoke_ok(result):
    # Ambiguity is a successful retrieval only with attributed excerpts.
    rows=result.get("evidence")
    return (result.get("status") in ("ok","partial","ambiguous")
            and isinstance(rows,list) and bool(rows)
            and all(isinstance(row,dict) and isinstance(row.get("url"),str)
                    and row["url"].startswith(("https://","http://"))
                    and isinstance(row.get("excerpt"),str) and bool(row["excerpt"].strip())
                    for row in rows)
            and result.get("evidence_quality")!="leads_only")
async def native_smoke():
    tool=Tools()
    ctx={"__user__":{"id":"fixture-"+secrets.token_hex(8)},"__metadata__":{"chat_id":"owui-smoke"}}
    checks={}
    probes={}
    async def probe(label,op,**args):
        start=time.monotonic()
        result=json.loads(await tool.search_web(op,**args,**ctx))
        probes[label]={"status":result.get("status"),"elapsed_ms":round((time.monotonic()-start)*1000),
                       "results":len(result.get("results",[])),"evidence":len(result.get("evidence",[])),
                       "video_page_references":len(result.get("video_page_references",[]))}
        for k in ("error","http_status","ranking","language"):
            if k in result:
                probes[label][k]=result[k]
        return result
    for profile in ("private","tor"):
        r=await probe(profile,"search",profile=profile,query="fixture")
        checks[profile+"_blocked"]=r.get("status")=="blocked" and r.get("profile")==profile
    r=await probe("tech","search",query="FRRouting BGP configuration documentation",category="tech",language="en",max_results=5)
    checks["native_tech"]=r.get("status") in ("ok","partial") and r.get("ranking")=="shared_q10" and r.get("language")=="en" and 1<=len(r.get("results",[]))<=5
    if not checks["native_tech"]:
        return {"status":"owui_smoke_failed","checks":checks,"probes":probes}
    r=await probe("image","search",query="Nalgene wide mouth water bottle",category="image",max_results=3)
    checks["image"]=r.get("status") in ("ok","partial") and bool(r.get("results"))
    r=await probe("video","search",query="FRRouting BGP tutorial",category="video",max_results=3)
    checks["video"]=r.get("status") in ("ok","partial") and bool(r.get("results") or r.get("video_page_references"))
    r=await probe("lookup","quick_lookup",query="FreeBSD",category="wiki",max_chars=1200)
    checks["lookup"]=lookup_smoke_ok(r)
    r=await probe("fetch","fetch",url="https://www.rfc-editor.org/rfc/rfc2606.html",mode="documentation",max_chars=3000)
    checks["fetch"]=r.get("status")=="ok" and bool(r.get("markdown"))
    # Synthetic PDF through existing attachment protocol, not the live OWUI DB.
    client=_native_client()
    user=identity("user",ctx["__user__"]["id"])
    chat=identity("chat",ctx["__metadata__"]["chat_id"])
    r=await asyncio.to_thread(client.execute,{"operation":"pdf"},user=user,chat=chat,
                              attachment=pdf_fixture(),mime="application/pdf")
    checks["pdf_roundtrip"]=r.get("status")=="ok" and r.get("page_count")==1 and r.get("attachment_cleanup")!="ttl_pending"
    probes["pdf"]={"status":r.get("status"),"page_count":r.get("page_count")}
    # Exercise the new URL grant route without fetching or uploading an image.
    r=await probe("visual_url_denial","reverse_image",url="https://127.0.0.1/image.jpg",mode="visual_similarity")
    checks["visual_url_denial"]=r.get("status")=="invalid_request" and r.get("error")=="request_denied"
    core=all(v for k,v in checks.items() if k not in ("image","video"))
    status="owui_smoke_failed" if not core else "owui_client_ready" if all(checks.values()) else "owui_client_ready_media_review"
    return {"status":status,"checks":checks,"probes":probes,"native_chat_call":"pending",
            "pdf_db_attachment":"pending","visual_upload":"not_requested"}

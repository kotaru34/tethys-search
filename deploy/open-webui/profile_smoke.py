# Executed alongside the generated native tool by product_check.py.
import secrets
import base64
import hashlib
from urllib.parse import urlsplit

def valid_onion_reference(url):
    try:
        parsed=urlsplit(url)
        host=parsed.hostname or ""
        if parsed.scheme not in ("http","https") or not host.endswith(".onion") or len(host)!=62 or parsed.username is not None or parsed.password is not None:
            return False
        raw=base64.b32decode(host[:-6].upper())
        return len(raw)==35 and raw[34:]==b"\x03" and raw[32:34]==hashlib.sha3_256(b".onion checksum"+raw[:32]+raw[34:]).digest()[:2]
    except (ValueError,TypeError,AttributeError):
        return False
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
        label=role+"_image"
        r=await probe(label,"search",profile=role,category="image",query="mountain landscape",language="en",max_results=3)
        hits=r.get("results",[])
        checks[label]=(r.get("status") in ("ok","partial") and r.get("profile")==role and isinstance(hits,list) and bool(hits)
                       and all(isinstance(x,dict) and x.get("profile")==role and x.get("image_url") for x in hits))
    label="tor_science_lookup"
    r=await probe(label,"quick_lookup",profile="tor",category="science",query="distributed storage systems",language="en",max_results=5,fetch_top=0)
    evidence=r.get("evidence",[])
    probes[label]["evidence"]=len(evidence) if isinstance(evidence,list) else 0
    checks[label]=(r.get("status") in ("ok","partial","ambiguous") and r.get("profile")=="tor"
        and r.get("fetched_documents")==0 and isinstance(evidence,list) and bool(evidence)
        and all(isinstance(x,dict) and x.get("profile")=="tor" and "arxiv" in x.get("engines",[]) for x in evidence))
    # Separate synthetic retrieval context to keep each fixed smoke group
    # within the existing per-user request budget.
    ctx["__user__"]={"id":"fixture-fetch-"+secrets.token_hex(8)}
    for label,role,url in (("private_fetch","private","https://www.rfc-editor.org/rfc/rfc2606.html"),
        ("tor_fetch","tor","https://www.rfc-editor.org/rfc/rfc2606.html"),
        ("tor_onion_fetch","tor","http://2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion/")):
        r=await probe(label,"fetch",profile=role,url=url,mode="auto" if label=="tor_onion_fetch" else "documentation",max_chars=3000)
        text=r.get("markdown","")
        checks[label]=(r.get("status") in ("ok","partial") and r.get("profile")==role and r.get("http_status")==200
            and isinstance(text,str) and len(text.strip())>=100 and (label!="tor_onion_fetch" or ("tor" in text.casefold() and valid_onion_reference(r.get("url")) and urlsplit(r["url"]).hostname==urlsplit(url).hostname)))
        probes[label]["chars"]=len(text) if isinstance(text,str) else 0
        probes[label]["http_status"]=r.get("http_status")
    label="tor_onion_search"
    r=await probe(label,"search",profile="tor",category="onion",query="Tor Project",language="en",max_results=3)
    hits=r.get("results",[])
    checks[label]=(r.get("status") in ("ok","partial") and r.get("profile")=="tor"
        and r.get("category")=="onion" and isinstance(hits,list) and 1<=len(hits)<=3
        and all(isinstance(x,dict) and x.get("profile")=="tor" and x.get("engines")==["ahmia"]
                and valid_onion_reference(x.get("url")) for x in hits))
    label="tor_v2_denied"
    r=await probe(label,"fetch",profile="tor",url="http://"+"a"*16+".onion/")
    checks[label]=r.get("status")=="invalid_request" and r.get("profile")=="tor" and r.get("error")=="obsolete_onion_v2"
    ctx["__user__"]={"id":"fixture-document-"+secrets.token_hex(8)}
    for role in ("private","tor"):
        label=role+"_document_lookup"
        r=await probe(label,"quick_lookup",profile=role,category="wiki",query="FreeBSD",language="en",max_results=3,fetch_top=1)
        evidence=r.get("evidence",[])
        checks[label]=(r.get("status") in ("ok","partial") and r.get("profile")==role
            and r.get("lookup_mode")=="document_enriched" and r.get("fetched_documents")==1
            and isinstance(evidence,list) and bool(evidence)
            and all(isinstance(x,dict) and x.get("profile")==role and isinstance(x.get("engines"),list) for x in evidence)
            and any(x.get("kind")=="document" and isinstance(x.get("excerpt"),str) and "freebsd" in x["excerpt"].casefold() for x in evidence))
        probes[label]["evidence"]=len(evidence) if isinstance(evidence,list) else 0
        probes[label]["fetched_documents"]=r.get("fetched_documents")
    label="tor_invalid_profile_preserved"
    r=await probe(label,"quick_lookup",profile="tor",category="image",query="fixture")
    checks[label]=r.get("status")=="invalid_request" and r.get("profile")=="tor"
    return {"status":"owui_client_ready" if all(checks.values()) else "owui_smoke_failed","checks":checks,"probes":probes}

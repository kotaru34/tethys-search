"""Authenticated family requests; never accept a browser-supplied identity."""
import hashlib
import re

FAMILY_PATHS={"model":"/reverse-image/search","consent":"/reverse-image/consent"}
FAMILY_HEADER=b"x-tethys-family-user"
MODES={"duplicate":("tineye_searxng",),
       "visual_similarity":("bing_visual","google_lens","iqdb"),
       "product":("bing_visual","google_lens"),
       "anime_scene":("trace.moe",)}
ACTIONS={"model":("execute",),"consent":("attachment_add","attachment_grant","attachment_remove","url_grant","image_preview")}

def family_request(role,headers,row):
    user=headers.get(FAMILY_HEADER,b"")
    if not re.fullmatch(rb"[A-Za-z0-9_-]{1,64}",user):
        raise ValueError("family_identity")
    if not isinstance(row,dict) or set(row)!={"action","session","request"}:
        raise ValueError("family_envelope")
    session=row["session"]
    if not isinstance(session,str) or not re.fullmatch(r"[a-f0-9]{32}",session):
        raise ValueError("family_session")
    action=row["action"]
    req=row["request"]
    if action not in ACTIONS[role] or not isinstance(req,dict) or req.get("profile") not in ("standard","private","tor"):
        raise ValueError("family_role")
    if role=="model" and req.get("operation")=="search":
        # Standard text search is native SearXNG; only the isolated profiles
        # use the existing authenticated gateway.
        if req.get("profile") not in ("private","tor") or set(req)-{"operation","profile","query","category","engine","language","max_results"}:
            raise ValueError("family_search_fields")
        if not isinstance(req.get("query"),str):
            raise ValueError("family_search_fields")
        return {"action":action,"user":"family_"+hashlib.sha256(b"family-visual-v1:"+user).hexdigest(),
                "chat":"browser_"+session,"request":req}
    if role=="model":
        if req.get("operation")!="reverse_image" or set(req)-{"operation","profile","attachment_id","url","mode","providers","consent_id","crop","hint","max_results"}:
            raise ValueError("family_visual_only")
        if ("url" in req)==("attachment_id" in req):
            raise ValueError("family_fields")
    elif action=="attachment_add":
        if set(req)!={"profile","mime","data_b64"} or req.get("mime") not in ("image/jpeg","image/png","image/webp"):
            raise ValueError("family_image_only")
    elif action=="image_preview":
        if set(req)!={"profile","url"} or not isinstance(req["url"],str):
            raise ValueError("family_fields")
    elif action=="attachment_remove":
        if set(req)!={"profile","attachment_id"}:
            raise ValueError("family_fields")
    else:
        source="url" if action=="url_grant" else "attachment_id"
        if set(req) not in ({"profile",source,"mode","providers"},{"profile",source,"mode","providers","crop"}):
            raise ValueError("family_fields")
    if action in ("execute","attachment_grant","url_grant"):
        mode=req.get("mode")
        provider=req.get("providers")
        if not isinstance(mode,str) or mode not in MODES or not isinstance(provider,list) or len(provider)!=1 or provider[0] not in MODES[mode]:
            raise ValueError("family_provider")
    return {"action":action,"user":"family_"+hashlib.sha256(b"family-visual-v1:"+user).hexdigest(),
            "chat":"browser_"+session,"request":req}

"""One synchronous tool entry point. The harness owns user/chat and consent.
No new services, processes, model calls, accounts or databases.
"""
from pathlib import Path
from .client import RemoteClient,MAX_INPUT
from .quality import compact

OPERATIONS=("search","fetch","quick_lookup","pdf","reverse_image")
PROFILES=("standard","private","tor")
VISUAL_MODES=("duplicate","visual_similarity","product","anime_scene")

# Register this single function in the harness. Attachments and consent are
# supplied by the harness for the current request, never read from JSON paths.
TOOL={"type":"function","function":{"name":"search_web",
    "description":"Search the web, fetch a URL, find compact sourced evidence, read the current PDF, or reverse-search the current image. Visual and market results are references, not verified products. Standard is available; Private/Tor are not yet admitted.",
    "parameters":{"type":"object","additionalProperties":False,"required":["operation"],"properties":{
        "operation":{"type":"string","enum":list(OPERATIONS)},
        "profile":{"type":"string","enum":list(PROFILES),"default":"standard"},
        "query":{"type":"string","maxLength":500},
        "language":{"type":"string","description":"Search language or locale, e.g. auto, en, de, uk"},
        "category":{"type":"string","enum":["standard","wiki","git","tech","image","video"]},
        "market":{"type":"string","enum":["aliexpress","amazon_de","ebay_de","ebay_com","kleinanzeigen"]},
        "url":{"type":"string","maxLength":8192},
        "mode":{"type":"string","enum":["auto","article","documentation","full","rendered",*VISUAL_MODES]},
        "hint":{"type":"string","maxLength":500,"description":"Visible object descriptors, e.g. brand, shape, colour. Used for visual ranking, not sent as a separate query."},
        "crop":{"type":"array","items":{"type":"integer","minimum":0,"maximum":1000},"minItems":4,"maxItems":4},
        "max_results":{"type":"integer","minimum":1,"maximum":20},
        "max_chars":{"type":"integer","minimum":300,"maximum":48000},
        "fetch_top":{"type":"integer","minimum":0,"maximum":2}
    }}}}

class SearchWeb:
    def __init__(self,host,ca,model_password,consent_password=None):
        self.model=RemoteClient(host,ca,"model",model_password)
        self.consent=RemoteClient(host,ca,"consent",consent_password) if consent_password else None

    @classmethod
    def from_files(cls,host,ca,model_secret,consent_secret=None):
        return cls(host,ca,Path(model_secret).read_text().strip(),
                   Path(consent_secret).read_text().strip() if consent_secret else None)

    def execute(self,args,*,user,chat,attachment=None,mime=None,allow_upload=False):
        if not isinstance(args,dict) or args.get("operation") not in OPERATIONS or args.get("profile","standard") not in PROFILES:
            return {"status":"invalid_request","error":"invalid_operation_or_profile"}
        request=dict(args)
        request.setdefault("profile","standard")
        op=request["operation"]
        allowed={
            "search":{"query","category","market","max_results","language","max_chars"},
            "fetch":{"url","mode","max_chars"},
            "quick_lookup":{"query","category","max_results","max_chars","fetch_top","language"},
            "pdf":set(),
            "reverse_image":{"mode","hint","crop","max_results"},
        }[op]|{"operation","profile"}
        if not set(request)<=allowed:
            return {"status":"invalid_request","error":"unexpected_fields"}
        if request["profile"]!="standard":
            return {"status":"blocked","profile":request["profile"],"error":"profile_not_admitted"}
        if op not in ("pdf","reverse_image"):
            if attachment is not None:
                return {"status":"invalid_request","error":"unexpected_attachment"}
            # One existing API request. Broaden candidate pool, not network
            # fan-out; returned result count still honors caller's budget.
            if op=="search":
                count=request.get("max_results",10)
                if type(count) is not int or not 1<=count<=20:
                    return {"status":"invalid_request","error":"invalid_limit"}
                upstream=request|{"max_results":20}
                result=self.model.search_web(user,chat,upstream)
                if result.get("ranking")=="shared_q10":
                    # Server already applied ranking and budget. Do not rank again.
                    result=dict(result)
                    result["results"]=result.get("results",[])[:count]
                    result["returned_count"]=len(result["results"])
                    return result
                return compact(result,request,count)
            return self.model.search_web(user,chat,request)
        if self.consent is None:
            return {"status":"unavailable","error":"attachment_client_not_configured"}
        if type(attachment) is not bytes or not 1<=len(attachment)<=MAX_INPUT:
            return {"status":"invalid_request","error":"attachment_required"}
        if op=="pdf":
            if mime!="application/pdf":
                return {"status":"invalid_request","error":"invalid_mime"}
        else:
            if allow_upload is not True:
                return {"status":"blocked","error":"explicit_visual_consent_required"}
            if mime not in ("image/jpeg","image/png","image/webp") or request.get("mode") not in VISUAL_MODES:
                return {"status":"invalid_request","error":"invalid_image_or_mode"}
            count=request.get("max_results",10)
            if type(count) is not int or not 1<=count<=20:
                return {"status":"invalid_request","error":"invalid_limit"}
        added=self.consent.add_attachment(user,chat,mime,attachment)
        if added.get("status")!="ok":
            return added
        aid=added.get("attachment_id")
        if not isinstance(aid,str):
            return {"status":"unavailable","error":"attachment_response"}
        try:
            request["attachment_id"]=aid
            if op=="reverse_image":
                providers=["trace.moe"] if request["mode"]=="anime_scene" else ["yandex_cbir"]
                grant=self.consent.grant_visual(user,chat,aid,request["mode"],providers,request.get("crop"))
                if grant.get("status")!="ok":
                    return grant
                cid=grant.get("consent_id")
                if not isinstance(cid,str):
                    return {"status":"unavailable","error":"consent_response"}
                request.update(providers=providers,consent_id=cid,max_results=count if request["mode"]=="anime_scene" else 20)
            result=self.model.search_web(user,chat,request)
            if op=="reverse_image":
                if request["mode"]=="anime_scene" and isinstance(result.get("matches"),list):
                    return result|{"matches":result["matches"][:count]}
                return compact(result,request,count)
            return result
        finally:
            # Existing vault also expires items if cleanup is unavailable.
            try:
                self.consent.remove_attachment(user,chat,aid)
            except (OSError,ValueError,TypeError):
                pass

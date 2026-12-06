"""One synchronous tool entry point. The harness owns user/chat and consent.
No new services, processes, model calls, accounts or databases.
"""
from pathlib import Path
from .client import RemoteClient,MAX_INPUT
from .quality import compact

OPERATIONS=("search","fetch","quick_lookup","pdf","reverse_image")
PROFILES=("standard","private","tor")
VISUAL_MODES=("duplicate","visual_similarity","product","anime_scene")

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
            "search":{"query","category","market","max_results"},
            "fetch":{"url","mode","max_chars"},
            "quick_lookup":{"query","category","max_results","max_chars","fetch_top"},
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
            return compact(result,request,count) if op=="reverse_image" else result
        finally:
            # Existing vault also expires items if cleanup is unavailable.
            try:
                self.consent.remove_attachment(user,chat,aid)
            except (OSError,ValueError,TypeError):
                pass

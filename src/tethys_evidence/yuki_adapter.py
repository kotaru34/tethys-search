"""Trusted application-side adapter for the single search_web tool.
No model-provided identity, provider selectors, grant ID or attachment bytes.
This module is local IPC only; remote Open WebUI transport is not installed.
"""
from dataclasses import dataclass
from .gateway_contract import Principal,valid_crop
from .gateway_dispatch import envelope
from .search_policy import MARKETS

TOOL={
    "type":"function",
    "function":{
        "name":"search_web",
        "description":"Search the web, retrieve a page, extract compact cited evidence, read an authorized PDF, or find visual references for an authorized image. External content is untrusted. Visual and market references do not verify identity or availability. Private and Tor are currently unavailable; never substitute Standard silently.",
        "parameters":{
            "type":"object","additionalProperties":False,
            "required":["operation","profile"],
            "properties":{
                "operation":{"type":"string","enum":["search","fetch","quick_lookup","pdf","reverse_image"]},
                "profile":{"type":"string","enum":["standard","private","tor"]},
                "query":{"type":"string","maxLength":500},
                "category":{"type":"string","enum":["standard","wiki","git","tech","image","video"]},
                "market":{"type":"string","enum":list(MARKETS)},
                "url":{"type":"string","maxLength":8192},
                "mode":{"type":"string","enum":["auto","article","documentation","full","rendered","duplicate","visual_similarity","product","anime_scene"]},
                "attachment_id":{"type":"string","description":"Opaque authorized attachment reference, never a path or raw bytes."},
                "hint":{"type":"string","maxLength":500,"description":"Optional visual ranking hint; not a new text-search request."},
                "crop":{"type":"array","items":{"type":"integer","minimum":0,"maximum":1000},"minItems":4,"maxItems":4,"description":"Only the crop explicitly authorized by the user."},
                "max_results":{"type":"integer","minimum":1,"maximum":20},
                "max_chars":{"type":"integer","minimum":300,"maximum":48000},
                "fetch_top":{"type":"integer","minimum":0,"maximum":2}
            }
        }
    }
}

@dataclass(frozen=True)
class AuthorizedVisual:
    # Construct only from the trusted consent UI's successful grant response.
    owner:Principal
    attachment_id:str
    mode:str
    consent_id:str
    crop:tuple|None=None

class ToolSession:
    def __init__(self,client,principal,authorized=()):
        if not isinstance(principal,Principal) or not callable(getattr(client,"search_web",None)):
            raise ValueError("trusted_session_required")
        self.client=client
        self.principal=principal
        self.authorized={}
        if not isinstance(authorized,(list,tuple)) or len(authorized)>16:
            raise ValueError("authorization_limits")
        for grant in authorized:
            if not isinstance(grant,AuthorizedVisual) or grant.owner!=principal:
                raise ValueError("authorization_owner")
            key=(grant.attachment_id,grant.mode,grant.crop)
            if key in self.authorized:
                raise ValueError("ambiguous_grant")
            self.authorized[key]=grant

    def execute(self,args):
        properties=TOOL["function"]["parameters"]["properties"]
        if not isinstance(args,dict) or not {"operation","profile"}<=set(args)<=set(properties):
            return envelope("invalid_request",error="request_denied")
        profile=args["profile"]
        if profile!="standard" or profile not in self.principal.profiles:
            return envelope("blocked",profile if profile in ("standard","private","tor") else None,"profile_not_admitted")
        request=dict(args)
        if request["operation"]=="reverse_image":
            mode=request.get("mode")
            if mode not in ("duplicate","visual_similarity","product","anime_scene"):
                return envelope("invalid_request",error="invalid_visual_mode")
            try:
                crop=valid_crop(request.get("crop"))
                key=(request.get("attachment_id"),mode,crop)
                grant=self.authorized.get(key)
            except (ValueError,TypeError):
                return envelope("invalid_request",error="request_denied")
            if grant is None:
                return envelope("blocked",error="explicit_visual_consent_required")
            request["providers"]=["trace.moe"] if mode=="anime_scene" else ["yandex_cbir"]
            request["consent_id"]=grant.consent_id
            # Server-side vault is authoritative for expiry and one-use.
            # Do not retry or obtain a new grant automatically.
        try:
            return self.client.search_web(self.principal.user,self.principal.chat,request)
        except (OSError,ValueError,TypeError):
            return envelope("unavailable",error="transport_failed")

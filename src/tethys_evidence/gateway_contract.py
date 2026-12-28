"""C008 trust-boundary prototype, not a network listener or root executor.

A future authenticated gateway constructs Principal from its transport identity.
Never deserialize Principal or upload consent grants from model JSON. The
attachment vault lives in RAM and is scoped to the authenticated user/chat.
"""
from dataclasses import dataclass
from urllib.parse import urlsplit
import hashlib
import re
import secrets
import threading
import time
from tethys_search.fetch_policy import FetchError,target
from .attachments import MAX_INPUT
from .visual_normalize import MODES
from .search_policy import MARKETS

CATEGORIES=("standard","wiki","git","tech","image","video","science","news","packages","community")
PROFILES=("standard","private","tor")
VISUAL_PROVIDERS=("bing_visual","google_lens","iqdb","tineye_searxng","trace.moe")
MAX_ATTACHMENTS=16
MAX_BYTES=32*1024*1024
ATTACHMENT_TTL=600
CONSENT_TTL=120
MAX_GRANTS=32
ID=re.compile(r"[A-Za-z0-9_-]{1,128}\Z")
HANDLE=re.compile(r"(?:img|grant)_[a-f0-9]{32}\Z")

class ContractError(ValueError):
    pass

def require(ok,code):
    if not ok:
        raise ContractError(code)

@dataclass(frozen=True)
class Principal:
    # Construct only by trusted authentication layer; not tool arguments.
    user:str
    chat:str
    profiles:tuple=("standard",)
    def __post_init__(self):
        require(isinstance(self.user,str) and ID.fullmatch(self.user) and
                isinstance(self.chat,str) and ID.fullmatch(self.chat),"invalid_principal")
        require(isinstance(self.profiles,tuple) and bool(self.profiles) and
                all(x in PROFILES for x in self.profiles),"invalid_principal")

@dataclass(frozen=True)
class Attachment:
    owner:Principal
    profile:str
    mime:str
    data:bytes
    sha256:str
    expiry:float

@dataclass(frozen=True)
class Consent:
    owner:Principal
    attachment_id:str
    sha256:str
    profile:str
    mode:str
    providers:tuple
    crop:tuple|None
    expiry:float

def public_image_url(raw):
    # Same input constraints as the existing C005 fetch_public_image
    # worker. DNS and resolved-address enforcement remain broker-side.
    try:
        require(isinstance(raw,str) and 1<=len(raw)<=2048,"invalid_url")
        parsed=urlsplit(raw)
        require(not parsed.query and not parsed.fragment,"invalid_url")
        t=target(raw,"standard")
        require(t.scheme=="https" and not t.literal and not t.onion and not urlsplit(t.url).query,"invalid_url")
        return t.url
    except (FetchError,ValueError,TypeError):
        raise ContractError("invalid_url") from None

def valid_crop(crop):
    if crop is None:
        return None
    require(isinstance(crop,list) and len(crop)==4 and all(type(x) is int for x in crop),"invalid_crop")
    x1,y1,x2,y2=crop
    require(0<=x1<x2<=1000 and 0<=y1<y2<=1000,"invalid_crop")
    return tuple(crop)

ROLE_DESTINATIONS={
    # One explicit destination per role. No implicit fallback, no cross-role combination.
    "duplicate":("tineye_searxng",),
    "visual_similarity":("bing_visual","google_lens","iqdb"),
    "product":("bing_visual","google_lens"),
    "anime_scene":("trace.moe",),
}

def admitted_visual(mode,providers):
    # Exactly one explicit external destination, chosen for its role.
    return len(providers) == 1 and providers[0] in ROLE_DESTINATIONS.get(mode, ())

def visual_destinations(mode,providers):
    require(mode in (*MODES,"anime_scene"),"invalid_visual_mode")
    # One explicit destination per role; the role table is the single source of truth.
    allowed=ROLE_DESTINATIONS.get(mode, ())
    require(isinstance(providers,list) and 1<=len(providers)<=len(allowed)
            and all(isinstance(p,str) and p in allowed for p in providers)
            and len(set(providers))==len(providers),"invalid_providers")
    return tuple(sorted(providers))

class AttachmentVault:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.lock=threading.RLock()
        self.items={}
        self.grants={}
        self.url_grants={}
    def _prune(self):
        now=self.clock()
        for k,v in list(self.items.items()):
            if v.expiry<=now:
                del self.items[k]
        for k,v in list(self.grants.items()):
            if v.expiry<=now or v.attachment_id not in self.items:
                del self.grants[k]
        for k,v in list(self.url_grants.items()):
            if v.expiry<=now:
                del self.url_grants[k]
    def _get(self,principal,attachment_id,profile):
        self._prune()
        obj=self.items.get(attachment_id) if isinstance(attachment_id,str) and HANDLE.fullmatch(attachment_id) else None
        require(obj is not None and obj.owner==principal and obj.profile==profile,"attachment_unavailable")
        return obj
    def add(self,principal,profile,mime,data):
        require(isinstance(principal,Principal) and profile in principal.profiles,"profile_denied")
        require(mime in ("image/jpeg","image/png","image/webp","application/pdf") and type(data) is bytes and
                0<len(data)<=MAX_INPUT,"attachment_limits")
        # MIME is an admission hint, not trusted parsing evidence.
        with self.lock:
            self._prune()
            require(len(self.items)<MAX_ATTACHMENTS and sum(len(x.data) for x in self.items.values())+len(data)<=MAX_BYTES,
                    "attachment_capacity")
            handle="img_"+secrets.token_hex(16)
            self.items[handle]=Attachment(principal,profile,mime,data,hashlib.sha256(data).hexdigest(),
                                          self.clock()+ATTACHMENT_TTL)
            return handle
    def grant(self,principal,attachment_id,profile,mode,providers,crop=None,*,profile_visual=False):
        # Called by a trusted user-facing consent path, not by search_web.
        dest=visual_destinations(mode,providers)
        box=valid_crop(crop)
        require(profile=="standard" or (profile_visual is True and profile in ("private","tor") and profile in principal.profiles),"profile_not_admitted")
        require(mode!="anime_scene" or box is None,"invalid_crop")
        with self.lock:
            item=self._get(principal,attachment_id,profile)
            require(item.mime.startswith("image/"),"attachment_type")
            require(len(self.grants)+len(self.url_grants)<MAX_GRANTS,"consent_capacity")
            handle="grant_"+secrets.token_hex(16)
            self.grants[handle]=Consent(principal,attachment_id,item.sha256,profile,mode,dest,box,
                                        min(item.expiry,self.clock()+CONSENT_TTL))
            return handle
    def consume(self,principal,attachment_id,profile,mode,providers,crop,grant_id):
        dest=visual_destinations(mode,providers)
        box=valid_crop(crop)
        with self.lock:
            item=self._get(principal,attachment_id,profile)
            grant=self.grants.get(grant_id) if isinstance(grant_id,str) and HANDLE.fullmatch(grant_id) else None
            require(grant is not None and grant.owner==principal and grant.attachment_id==attachment_id
                    and grant.sha256==item.sha256 and grant.profile==profile and grant.mode==mode
                    and grant.providers==dest and grant.crop==box,"consent_required")
            del self.grants[grant_id]
            return item.data
    def grant_url(self,principal,url,profile,mode,providers,crop=None,*,profile_visual=False):
        require(isinstance(principal,Principal) and profile in principal.profiles and (profile=="standard" or (profile_visual is True and profile in ("private","tor"))),"profile_denied")
        normalized=public_image_url(url)
        dest=visual_destinations(mode,providers)
        box=valid_crop(crop)
        require(admitted_visual(mode,providers) and (mode!="anime_scene" or box is None),"provider_not_admitted")
        digest=hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        with self.lock:
            self._prune()
            require(len(self.grants)+len(self.url_grants)<MAX_GRANTS,"consent_capacity")
            handle="grant_"+secrets.token_hex(16)
            self.url_grants[handle]=Consent(principal,"",digest,profile,mode,dest,box,self.clock()+CONSENT_TTL)
            return handle

    def consume_url(self,principal,url,profile,mode,providers,crop,grant_id):
        normalized=public_image_url(url)
        digest=hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        dest=visual_destinations(mode,providers)
        box=valid_crop(crop)
        with self.lock:
            self._prune()
            grant=self.url_grants.get(grant_id) if isinstance(grant_id,str) and HANDLE.fullmatch(grant_id) else None
            require(grant is not None and grant.owner==principal and grant.sha256==digest and
                    grant.profile==profile and grant.mode==mode and grant.providers==dest and grant.crop==box,"consent_required")
            del self.url_grants[grant_id]
            return normalized

    def read_pdf(self,principal,attachment_id,profile):
        with self.lock:
            item=self._get(principal,attachment_id,profile)
            require(item.mime=="application/pdf","attachment_type")
            return item.data
    def remove(self,principal,attachment_id,profile):
        with self.lock:
            self._get(principal,attachment_id,profile)
            del self.items[attachment_id]
            self._prune()

def string(value,limit,code):
    require(isinstance(value,str) and 1<=len(value)<=limit and not any(ord(c)<32 for c in value),code)
    return value

def integer(value,lo,hi,code):
    require(type(value) is int and lo<=value<=hi,code)
    return value

def fields(row,needed,optional=()):
    require(set(needed)<=set(row)<=set(needed)|set(optional),"invalid_fields")

def plan(row,principal,vault,*,internal_fetch=False,profile_fetch=False,profile_visual=False):
    """Compile typed tool JSON to internal operation. Never executes it."""
    require(isinstance(principal,Principal) and isinstance(vault,AttachmentVault),"authentication_required")
    require(isinstance(row,dict) and isinstance(row.get("operation"),str),"invalid_request")
    profile=row.get("profile")
    require(profile in principal.profiles,"profile_denied")
    # Fetch admission is supplied by the authenticated gateway, not row fields.
    require(profile=="standard" or (profile in ("private","tor") and ((profile_fetch is True and row["operation"]=="fetch") or (profile_visual is True and row["operation"]=="reverse_image"))),"profile_not_admitted")
    op=row["operation"]
    base={"operation","profile"}
    if op in ("search","quick_lookup"):
        fields(row,base|{"query"},{"category","max_results","max_chars","fetch_top","language","refresh"} if op=="quick_lookup" else {"category","max_results","market","language","max_chars","video_scope","refresh"})
        category=row.get("category","standard")
        require(category in CATEGORIES,"invalid_category")
        query=string(row["query"],500,"invalid_query")
        count=integer(row.get("max_results",10),1,20,"invalid_limit")
        result={"operation":op,"profile":profile,"category":category,"query":query,"max_results":count}
        if "refresh" in row:
            require(type(row["refresh"]) is bool,"invalid_refresh")
            result["refresh"]=row["refresh"]
        if "video_scope" in row:
            require(op=="search" and category=="video" and row["video_scope"] in ("all","youtube","federated"),"invalid_video_scope")
            result["video_scope"]=row["video_scope"]
        if "language" in row:
            from tethys_quality.policy import language
            try:
                result["language"]=language(row["language"])
            except ValueError:
                raise ContractError("invalid_language") from None
        if op=="search" and "max_chars" in row:
            result["max_chars"]=integer(row["max_chars"],1000,48000,"invalid_limit")
        if op=="search" and "market" in row:
            require(category=="standard" and isinstance(row["market"],str) and row["market"] in MARKETS,"invalid_market")
            result["market"]=row["market"]
        if op=="quick_lookup":
            require(category in ("standard","wiki","git","tech"),"invalid_lookup_category")
            result["fetch_top"]=integer(row.get("fetch_top",0),0,2,"invalid_limit")
            result["max_chars"]=integer(row.get("max_chars",1100 if result["fetch_top"]==0 else 2400),300,6000,"invalid_limit")
        return result
    if op=="fetch":
        fields(row,base|{"url"},{"mode","max_chars","offset","section","refresh"})
        url=string(row["url"],8192,"invalid_url")
        try:
            url=target(url,profile).url
        except FetchError:
            raise ContractError("invalid_url") from None
        mode=row.get("mode","documentation")
        require(mode in ("documentation","auto","rendered","full","article"),"invalid_fetch_mode")
        result={"operation":"fetch","profile":profile,"url":url,"mode":mode,
                "max_chars":integer(row.get("max_chars",12000),1000,160000 if internal_fetch else 48000,"invalid_limit")}
        if "offset" in row:
            result["offset"]=integer(row["offset"],0,160000,"invalid_offset")
        if "section" in row:
            require(not result.get("offset"),"section_offset_conflict")
            result["section"]=string(row["section"],200,"invalid_section").strip()
            require(bool(result["section"]),"invalid_section")
        if "refresh" in row:
            require(type(row["refresh"]) is bool and not (row["refresh"] and result.get("offset")),"invalid_refresh")
            result["refresh"]=row["refresh"]
        return result
    if op=="pdf":
        fields(row,base|{"attachment_id"})
        return {"operation":"pdf_text","data":vault.read_pdf(principal,row["attachment_id"],profile)}
    if op=="reverse_image":
        require(("attachment_id" in row)!=("url" in row),"invalid_fields")
        source="url" if "url" in row else "attachment_id"
        fields(row,base|{source,"mode","providers","consent_id"},{"crop","hint","max_results"})
        mode=row["mode"]
        providers=visual_destinations(mode,row["providers"])
        crop=row.get("crop")
        valid_crop(crop)
        hint=row.get("hint","")
        require(isinstance(hint,str) and len(hint)<=500,"invalid_query")
        count=integer(row.get("max_results",10),1,20,"invalid_limit")
        if source=="url":
            value={"url":vault.consume_url(principal,row["url"],profile,mode,row["providers"],crop,row["consent_id"])}
        else:
            value={"data":vault.consume(principal,row["attachment_id"],profile,mode,row["providers"],crop,row["consent_id"])}
        return {"operation":"reverse_image" if mode=="anime_scene" else "visual_search","profile":profile,
                "mode":mode,"providers":list(providers),"crop":crop,"hint":hint,"max_results":count}|value
    raise ContractError("invalid_operation")

"""C008 internal dispatch core. No listener, subprocess, sudo or authentication.
Caller MUST supply a Principal from trusted transport authentication, a vault,
and a trusted backend callable. Never expose this directly as a model tool.
"""
import base64
import contextlib
from collections import deque
from datetime import datetime,timezone
import json
import math
import threading
import time

from .gateway_contract import AttachmentVault,ContractError,Principal,plan,admitted_visual
from tethys_quality.policy import fields as search_fields
from tethys_quality.profile_search import compile_search, compile_lookup, PROFILES as PRIVATE_PROFILES
from .gateway_cache import ReadingCache,TTL,SNAPSHOT_CHARS,cache_key,cacheable,document_window
from .thumbnail_budget import ThumbnailBudget

MAX_RESPONSE=256*1024
WINDOW=60
PER_PRINCIPAL=6
GLOBAL=24
MAX_PRINCIPALS=128
SAFE_CONTRACT_ERRORS=frozenset(("invalid_fields","invalid_category","invalid_lookup_category","invalid_query","invalid_limit","invalid_language","invalid_market","invalid_url","invalid_fetch_mode","invalid_offset","invalid_section","section_offset_conflict","invalid_refresh","invalid_video_scope","invalid_operation","attachment_unavailable","attachment_type","consent_required","invalid_visual_mode","invalid_providers","invalid_crop"))

def contract_code(exc):
    return str(exc) if isinstance(exc,ContractError) and str(exc) in SAFE_CONTRACT_ERRORS else "request_denied"

STATUS=("ok","partial","no_results","insufficient","ambiguous","conflicting","blocked","unavailable","unsupported","rate_limited","invalid_request","rejected")
# The public-facing projection excludes HTTP traces, credentials, raw
# provider payloads, byte fields and operator details.
PUBLIC_FIELDS={
    "search_live":("results","category","language","ranking","candidate_count","returned_count","foreign_rows","unresponsive_engines","errors","engines_returned","engine_failures","blocked_engines","market","outside_market_rows","result_kind","availability_verified","identity_verified","video_page_references","video_scope","weak_video_rows"),
    "quick_lookup_live":("engine_failures","lookup_mode","lookup_ms","topics_omitted","weak_sources_omitted","competing_contexts","evidence_url_count","evidence_quality","next_step","engines_returned","blocked_engines","search_errors","language","evidence","evidence_chars","possible_numeric_disagreement","search_sources","snippet_sources","structured_sources","search_status","structured_provenance","fetched_documents","fetch_attempted","fetch_requested","fetch_errors","unresponsive_engines"),
    "fetch_live":("url","title","markdown","content_type","http_status","truncated","extraction_method","method","warnings","redirects","media_assets","canonical_url","canonical_verified","canonical_provenance","cache_ttl_seconds"),
    "pdf_text":("pages","page_count","truncated","text_chars","chars","ocr_performed","ocr_required","text_layer","empty_text_pages","pages_examined","ocr_status","ocr_attempted_pages","ocr_pages","ocr_pending_pages","ocr_languages"),
    "reverse_image":("provider","matches","http_status"),
    "visual_search":("mode","matches","source_evidence","image_hints","identity_verified","score_semantics","providers","title_only_association_count","contextual_leads"),
}
# Defense in depth against accidental raw byte fields nested in output.
FORBIDDEN_KEYS=frozenset(("data_b64","image_b64","api_key","consent_id","attachment_id","raw","body","cookie","cookies","authorization","http_trace","page_schema","acquisition"))

def envelope(status,profile="standard",error=None):
    result={"schema_version":"1.0","status":status,"profile":profile,
            "retrieved_at":datetime.now(timezone.utc).isoformat()}
    if error is not None:
        result["error"]=error
    return result

def backend_request(p):
    op=p["operation"]
    if op in ("search","quick_lookup"):
        search_fields(p["query"],p["category"],p.get("language","auto"),p.get("market"))
        return dict({k:v for k,v in p.items() if k!="refresh"},operation="search_live" if op=="search" else "quick_lookup_live")
    if op=="fetch":
        return dict({k:v for k,v in p.items() if k not in ("refresh","offset","section")},operation="fetch_live" if p["profile"]=="standard" else "profile_fetch_live")
    if op=="pdf_text":
        return {"operation":"pdf_text","data_b64":base64.b64encode(p["data"]).decode("ascii")}
    if op=="reverse_image":
        if p["providers"]!=["trace.moe"] or p["crop"] is not None:
            raise ContractError("provider_not_admitted")
        return {"operation":op,"profile":p["profile"],"provider":"trace.moe",
                "api_key":None,"consent":True}|({"url":p["url"]} if "url" in p else {"data_b64":base64.b64encode(p["data"]).decode("ascii")})
    if op=="visual_search":
        if not admitted_visual(p["mode"],p["providers"]):
            raise ContractError("provider_not_admitted")
        return {"operation":op,"profile":p["profile"],"providers":p["providers"],"consent":True,
                "mode":p["mode"],"crop":p["crop"],"hint":p["hint"],"max_results":p["max_results"]}|({"url":p["url"]} if "url" in p else {"data_b64":base64.b64encode(p["data"]).decode("ascii")})
    raise ContractError("invalid_operation")

def public_value(value,depth=0):
    if depth>12:
        raise ValueError("response_depth")
    if value is None or type(value) in (str,int,float,bool):
        return value
    if isinstance(value,list):
        if len(value)>120:
            raise ValueError("response_items")
        return [public_value(x,depth+1) for x in value]
    if isinstance(value,dict):
        if len(value)>64:
            raise ValueError("response_fields")
        return {k:public_value(v,depth+1) for k,v in value.items()
                if isinstance(k,str) and k.casefold() not in FORBIDDEN_KEYS}
    raise ValueError("response_type")

# Fixed worker codes, never provider text or URLs.
VISUAL_ERRORS=frozenset("""
public_image_url_required image_http_status image_content_type visual_fixture_unavailable
provider_rate_limited provider_blocked visual_schema_changed invalid_image image_budget image_too_large
provider_not_admitted provider_challenge provider_consent_required profile_visual_not_admitted
profile_runtime_unverified profile_policy_changed profile_network_invalid profile_policy_migration_required
provider_http provider_redirect provider_content_type provider_failed worker_failed visual_module_import_failed
provider_redirect_blocked provider_redirect_loop provider_redirect_budget provider_login_required
provider_text_search_redirect provider_signature_required visual_body_budget upload_budget sanitized_jpeg_required
image_digest_mismatch invalid_base64 invalid_visual_mode visual_endpoint_blocked
deadline timeout dns_failed dns_no_ipv4 tls_failed transport_failed tor_connect_failed tor_dns_failed
tor_auth_failed tor_auth_unavailable socks_eof invalid_proxy_binding visual_namespace_mismatch
header_budget body_budget byte_budget request_budget incomplete_body ambiguous_header ambiguous_framing
unsupported_content_encoding destination_blocked onion_boundary redirect_budget redirect_loop
""".split())
VISUAL_PROVIDERS=frozenset(("yandex_cbir","iqdb","trace.moe","bing_visual","google_lens"))

def visual_diagnostics(out,result):
    if result.get("stage") in ("image_acquisition","image_normalization","visual_providers"):
        out["stage"]=result["stage"]
    if isinstance(result.get("error"),str) and result["error"] in VISUAL_ERRORS:
        out["error"]=result["error"]
    if type(result.get("http_status")) is int and 100<=result["http_status"]<=599:
        out["http_status"]=result["http_status"]
    raw=result.get("providers")
    if not isinstance(raw,list):
        return
    rows=[]
    for item in raw[:2]:
        if not isinstance(item,dict) or not isinstance(item.get("provider"),str) or item["provider"] not in VISUAL_PROVIDERS or item.get("status") not in STATUS:
            continue
        row={k:item[k] for k in ("provider","status")}
        if isinstance(item.get("error"),str) and item["error"] in VISUAL_ERRORS:
            row["error"]=item["error"]
        if type(item.get("http_status")) is int and 100<=item["http_status"]<=599:
            row["http_status"]=item["http_status"]
        rows.append(row)
    out["providers"]=rows
    if len(rows)==1 and out["status"]=="unavailable" and out.get("error")=="backend_unavailable":
        row=rows[0]
        if row.get("status")=="rate_limited" or row.get("error")=="provider_rate_limited" or row.get("http_status")==429:
            out.update(status="rate_limited",error="provider_rate_limited")
        elif row.get("status")=="blocked" or row.get("error")=="provider_blocked" or row.get("http_status") in (401,403):
            out.update(status="blocked",error="provider_blocked")
        elif row.get("error"):
            out["error"]=row["error"]
        if "http_status" in row:
            out["http_status"]=row["http_status"]

def public_response(op,result,limit=None,*,snapshot=False,profile="standard"):
    if profile!="standard" and (profile not in PRIVATE_PROFILES or op not in ("profile_fetch_live","visual_search","reverse_image")):
        raise ValueError("backend_profile_mismatch")
    if not isinstance(result,dict) or result.get("status") not in STATUS:
        raise ValueError("backend_response")
    if result.get("profile","standard" if profile=="standard" else None)!=profile:
        raise ValueError("backend_profile_mismatch")
    status=result["status"]
    if status=="rejected":
        status="invalid_request"
    out=envelope(status,profile)
    for k in PUBLIC_FIELDS["fetch_live" if op=="profile_fetch_live" else op]:
        if k in result and not (k=="providers" and op=="visual_search"):
            out[k]=public_value(result[k])
    if limit is not None:
        for k in ("results","matches","image_hints","source_evidence","contextual_leads"):
            if isinstance(out.get(k),list):
                out[k]=out[k][:limit]
    if op=="visual_search":
        # Provider match labels are not commerce verification. Even a direct
        # product row is only evidence of a candidate from the provider.
        out.update({"result_kind":"visual_references","availability_verified":False,
                    "identity_verified":False,"market_search_required":True})
        for key in ("matches","source_evidence","image_hints","contextual_leads"):
            for item in out.get(key,[]) if isinstance(out.get(key),list) else []:
                if isinstance(item,dict):
                    item["availability_verified"]=False
                    item["identity_verified"]=False
    if op=="search_live" and "market" in out:
        out.update({"result_kind":"market_references","availability_verified":False,"identity_verified":False})
        for item in out.get("results",[]) if isinstance(out.get("results"),list) else []:
            if isinstance(item,dict):
                item["availability_verified"]=False
                item["identity_verified"]=False
    if status not in ("ok","partial","no_results","insufficient","ambiguous","conflicting"):
        # Never pass free-form backend errors from untrusted providers.
        out["error"]="backend_"+status
    if result.get("error") in ("operator_review_required","backend_revision_denied","c005_object_missing","c005_checkout_revision","c005_base_changed","c005_receipt_not_accepted","checkout_dirty","untrusted_checkout","memory_headroom","worker_schema","backend_request_denied"):
        out["error"]=result["error"]
    if status=="rate_limited" and result.get("error")=="c005_busy":
        out["error"]="c005_busy"
    if result.get("fault_reason") in ("operator_failed","c005_object_missing","worker_runtime_failed","upload_process_remains_guard_retained","stale_guard_review","standard_core_changed","network_preflight","profile_upload_cleanup_failed","visual_namespace_mismatch","stale_profile_job","profile_uid_busy","operator_protocol","operator_timeout","operator_io","fault_marker_busy","operator_inflight_or_review_required"):
        out["fault_reason"]=result["fault_reason"]
    if op in ("fetch_live","profile_fetch_live") and result.get("error") in ("access_interstitial","no_extracted_text","profile_fetch_not_admitted","profile_runtime_unverified","profile_policy_changed","profile_network_invalid","profile_policy_migration_required","invalid_url","invalid_onion","onion_requires_tor","destination_blocked","onion_boundary","http_status","runtime_profile_postflight"):
        out["error"]=result["error"]
    if op in ("reverse_image","visual_search"):
        visual_diagnostics(out,result)
    if op=="pdf_text" and result.get("status")=="insufficient" and result.get("text_layer")=="none":
        out["error"]="no_text_layer"
    if len(json.dumps(out,ensure_ascii=True,allow_nan=False).encode())>(2*1024*1024+256*1024 if snapshot else MAX_RESPONSE):
        raise ValueError("response_budget")
    return out

class Gateway:
    def __init__(self,vault,backend,clock=time.monotonic,*,profile_search=(),profile_fetch=(),profile_visual=(),rate_limited=lambda _: True):
        if not isinstance(vault,AttachmentVault) or not callable(backend):
            raise ValueError("gateway_config")
        if not isinstance(profile_search,tuple) or len(set(profile_search))!=len(profile_search) or any(x not in PRIVATE_PROFILES for x in profile_search):
            raise ValueError("profile_search_config")
        if not isinstance(profile_fetch,tuple) or any(x not in profile_search for x in profile_fetch) or len(set(profile_fetch))!=len(profile_fetch):
            raise ValueError("profile_fetch_config")
        if not isinstance(profile_visual,tuple) or len(set(profile_visual))!=len(profile_visual) or any(x not in profile_fetch for x in profile_visual):
            raise ValueError("profile_visual_config")
        self.profile_visual=profile_visual
        self.profile_fetch=profile_fetch
        self.profile_search=profile_search
        self.vault=vault
        self.backend=backend
        self.clock=clock
        if not callable(rate_limited):
            raise ValueError("rate_policy")
        self.rate_limited=rate_limited
        self.active=threading.Lock()
        self.lock=threading.Lock()
        self.global_times=deque()
        self.principals={}
        self.cache=ReadingCache(clock)
        self.thumbnail_budget=ThumbnailBudget(clock)

    @contextlib.contextmanager
    def _reserve_thumbnail(self):
        # Share the same backend lane as normal model execution. Never
        # wait, queue or release a lock owned by an existing AI request.
        granted=self.active.acquire(blocking=False)
        try:
            yield granted
        finally:
            if granted:
                self.active.release()

    def render_thumbnail(self,principal,query,secret):
        # Internal entry point for a future authenticated browser adapter.
        # No model request field accepts a secret or thumbnail operation.
        return self.thumbnail_budget.request_backend(principal,query,secret,self.backend,self._reserve_thumbnail)

    def _prune_budget(self,now):
        for q in [self.global_times,*self.principals.values()]:
            while q and q[0]<=now-WINDOW:
                q.popleft()
        self.principals={k:q for k,q in self.principals.items() if q}

    def budget(self,principal):
        now=self.clock()
        with self.lock:
            self._prune_budget(now)
            q=self.principals.get(principal.user,())
            remaining=min(PER_PRINCIPAL-len(q),GLOBAL-len(self.global_times))
            waits=[]
            if len(q)>=PER_PRINCIPAL:
                waits.append(q[0]+WINDOW-now)
            if len(self.global_times)>=GLOBAL:
                waits.append(self.global_times[0]+WINDOW-now)
            return {"remaining":max(0,remaining),"user_limit":PER_PRINCIPAL,
                    "window_seconds":WINDOW,"retry_after_seconds":max(0,math.ceil(max(waits,default=0)))}

    def budget_fields(self,principal):
        return {"budget": self.budget(principal)} if self.rate_limited(principal) else {}

    def admit(self,principal):
        # Trusted AI clients have no rolling request quota. Do not charge
        # their requests against the family pool or expose quota metadata.
        if not self.rate_limited(principal):
            return True
        now=self.clock()
        key=principal.user
        with self.lock:
            self._prune_budget(now)
            if len(self.global_times)>=GLOBAL or (key not in self.principals and len(self.principals)>=MAX_PRINCIPALS):
                return False
            q=self.principals.setdefault(key,deque())
            if len(q)>=PER_PRINCIPAL:
                return False
            q.append(now)
            self.global_times.append(now)
            return True

    def execute_private_search(self,row,principal,profile):
        # Private requests share the execution lane and caller rate policy.
        # Never populate or read Standard caches from this path.
        if profile not in self.profile_search or profile not in principal.profiles:
            return envelope("blocked",profile,"profile_not_admitted")
        lookup=row.get("operation")=="quick_lookup"
        try:
            _,_,_,limit,_,_=(compile_lookup if lookup else compile_search)(row)
            if lookup and row.get("fetch_top",0) and profile not in self.profile_fetch:
                return envelope("blocked",profile,"profile_lookup_fetch_unavailable")
        except (ValueError,TypeError):
            return envelope("unsupported",profile,"profile_lookup_scope" if lookup else "profile_search_scope")
        if not self.active.acquire(blocking=False):
            return envelope("rate_limited",profile,"backend_busy")
        try:
            if not self.admit(principal):
                return envelope("rate_limited",profile,"request_budget")
            result=self.backend(dict(row,operation="profile_lookup_live" if lookup else "profile_search_live"))
            if not isinstance(result,dict) or result.get("status") not in STATUS:
                raise ValueError("backend_response")
            if result.get("profile")!=profile:
                # The root broker may produce an infrastructure error without
                # a profile. No result or successful status can cross profiles.
                if result.get("status") not in ("unavailable","rate_limited","invalid_request") or ("results" in result or "evidence" in result) or result.get("profile") is not None:
                    raise ValueError("backend_profile_mismatch")
                code=result.get("error")
                if code=="operator_review_required":
                    reply=envelope(result["status"],profile,code)
                    if isinstance(result.get("fault_reason"),str):
                        reply["fault_reason"]=result["fault_reason"][:100]
                    return reply
                return envelope(result["status"],profile,"backend_"+result["status"])
            out=envelope(result["status"],profile)
            key="evidence" if lookup else "results"
            fields=PUBLIC_FIELDS["quick_lookup_live" if lookup else "search_live"]
            for k in (*fields,"weak_bing_rows","category"):
                if k in result:
                    out[k]=public_value(result[k])
            hits=out.get(key,[])
            if (result.get("status") in ("ok","partial","no_results","insufficient","ambiguous") and key not in out) or not isinstance(hits,list) or any(not isinstance(x,dict) or x.get("profile")!=profile for x in hits):
                raise ValueError("backend_profile_mismatch")
            out[key]=hits[:limit]
            if not lookup:
                out["returned_count"]=len(out[key])
            if result.get("status") not in ("ok","partial","no_results","insufficient","ambiguous"):
                out["error"]=result.get("error") if result.get("error") in ("profile_not_admitted","profile_search_failed","profile_runtime_unverified","profile_policy_changed","profile_network_invalid","profile_policy_migration_required","profile_search_scope","profile_lookup_scope","profile_lookup_fetch_unavailable","profile_provider_not_configured","c005_busy") else "backend_"+result["status"]
            if out.get("status")=="insufficient" and out.get("weak_bing_rows",0):
                out["error"]="low_relevance"
            out.update(self.budget_fields(principal),cache_hit=False)
            if len(json.dumps(out,ensure_ascii=True,allow_nan=False).encode())>MAX_RESPONSE:
                raise ValueError("response_budget")
            return out
        except Exception:
            return envelope("unavailable",profile,"backend_failed")
        finally:
            self.active.release()

    def execute(self,row,principal):
        if not isinstance(principal,Principal):
            return envelope("blocked",error="authentication_required")
        profile=row.get("profile") if isinstance(row,dict) else None
        private_fetch=profile in self.profile_fetch and isinstance(row,dict) and row.get("operation")=="fetch"
        private_visual=profile in self.profile_visual and isinstance(row,dict) and row.get("operation")=="reverse_image"
        if profile in PRIVATE_PROFILES and profile in self.profile_search and not (private_fetch or private_visual):
            return self.execute_private_search(row,principal,profile)
        if profile not in principal.profiles or (profile!="standard" and not (private_fetch or private_visual)):
            return envelope("blocked",profile if profile in ("standard","private","tor") else None,"profile_not_admitted")
        def respond(out,hit=False):
            out=dict(out)
            out.update(self.budget_fields(principal))
            out["cache_hit"]=hit
            if len(json.dumps(out,ensure_ascii=True,allow_nan=False).encode())>MAX_RESPONSE:
                return envelope("unavailable",profile,error="response_budget")|self.budget_fields(principal)|{"cache_hit":hit}
            return out
        p=None
        request=None
        key=None
        op=row.get("operation")
        # Validate pure text requests before cache lookup and budget charge.
        # Attachment grants are never consumed while checking the cache.
        if op in TTL:
            try:
                p=plan(row,principal,self.vault,profile_fetch=private_fetch,profile_visual=private_visual)
                request=backend_request(p)
                key=cache_key(principal,p)
            except (ContractError,ValueError,TypeError) as exc:
                return respond(envelope("invalid_request",profile,error=contract_code(exc)))
            if not p.get("refresh"):
                cached,remaining=self.cache.get_with_ttl(key)
                if cached is not None:
                    if op=="quick_lookup":
                        cached["cache_remaining_seconds"]=remaining
                    return respond(document_window(cached,p) if op=="fetch" else cached,True)
                if op=="fetch" and p.get("offset"):
                    return respond(envelope("insufficient",profile,error="snapshot_expired"))
        if not self.active.acquire(blocking=False):
            return respond(envelope("rate_limited",profile,error="backend_busy"))
        try:
            if row.get("operation")=="reverse_image" and not admitted_visual(row.get("mode"),row.get("providers")):
                return respond(envelope("unsupported",profile,error="provider_not_admitted"))
            if not self.admit(principal):
                return respond(envelope("rate_limited",profile,error="request_budget"))
            if request is None:
                try:
                    p=plan(row,principal,self.vault,profile_fetch=private_fetch,profile_visual=private_visual)
                    request=backend_request(p)
                except (ContractError,ValueError,TypeError) as exc:
                    return respond(envelope("invalid_request",profile,error=contract_code(exc)))
            try:
                if key is not None and p.get("refresh"):
                    self.cache.remove(key)
                if op=="fetch":
                    # Use one existing C005 bounded extraction, then page it.
                    request["max_chars"]=SNAPSHOT_CHARS
                started=self.clock()
                result=self.backend(request)
                if (self.clock()-started<=2 and isinstance(result,dict) and result.get("status")=="rate_limited"
                        and result.get("error")=="c005_busy"):
                    # Operator explicitly confirmed no job entered the C005 lock.
                    # Reuse the already validated/consumed plan, not the grant.
                    time.sleep(0.25)
                    result=self.backend(request)
                if (private_fetch or private_visual) and isinstance(result,dict) and result.get("profile") is None and result.get("status") in ("unavailable","rate_limited","invalid_request") and set(result)<={"status","error","error_type","fault_reason"}:
                    result=dict(result,profile=profile)
                out=public_response(request["operation"],result,p.get("max_results"),snapshot=op=="fetch",profile=profile)
                retained=False
                if key is not None and cacheable(op,out):
                    lifetime=TTL[op] if op!="fetch" else min(TTL[op],out["cache_ttl_seconds"])
                    if op=="quick_lookup" and (out.get("status")=="partial" or out.get("search_status")=="partial"):
                        lifetime=min(lifetime,60)
                    # Lead-only results are deliberately not reused for factual lookup.
                    if out.get("evidence_quality")!="leads_only":
                        retained=self.cache.put(key,out,lifetime)
                    if op=="quick_lookup" and retained:
                        out["cache_remaining_seconds"]=lifetime
                if op=="fetch":
                    out=document_window(out,p)
                    if not retained and "next_offset" in out:
                        # Cannot continue a snapshot which is not retained.
                        out.pop("next_offset",None)
                        out["continuation_unavailable"]="origin_freshness_or_cache_budget"
                return respond(out)
            except Exception:
                return respond(envelope("unavailable",profile,error="backend_failed"))
        finally:
            self.active.release()


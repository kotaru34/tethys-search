"""Local trusted-bridge protocol. Linux peer UIDs establish *service* roles.
A bridge must authenticate the real user/chat before forming the envelope.
Never let model JSON form the outer envelope or the consent role's actions.
"""
import base64
import binascii
import os
import re
import socket
from .attachments import MAX_INPUT
from .gateway_contract import AttachmentVault,ContractError,Principal,admitted_visual,public_image_url
from .gateway_dispatch import Gateway,MAX_RESPONSE,envelope
from .gateway_wire import MAX_REQUEST,MAX_REPLY,exchange,serve_connection

class LocalGateway:
    def __init__(self,backend,*,profile_search=(),profile_fetch=(),profile_visual=()):
        self.vault=AttachmentVault()
        # The trusted family bridge constructs this namespace itself;
        # browser input cannot select a user identity. The authenticated AI
        # bridge is not subject to artificial per-minute quotas.
        self.gateway=Gateway(self.vault,backend,profile_search=profile_search,profile_fetch=profile_fetch,profile_visual=profile_visual,
                             rate_limited=lambda p: re.fullmatch(r"family_[0-9a-f]{64}",p.user) is not None)
        self.profile_search=profile_search
        self.profile_visual=profile_visual

    def prune(self):
        with self.vault.lock:
            self.vault._prune()
        self.gateway.cache.prune()

    def handle(self,role,row):
        try:
            if set(row)!={"action","user","chat","request"} or not isinstance(row["request"],dict):
                raise ValueError("invalid_envelope")
            p=Principal(row["user"],row["chat"],("standard",))
            req=row["request"]
            action=row["action"]
            if role=="model":
                if action!="execute":
                    return envelope("blocked",error="role_denied")
                if req.get("profile") in self.profile_search:
                    p=Principal(row["user"],row["chat"],("standard",)+self.profile_search)
                return self.gateway.execute(req,p)
            if role!="consent":
                return envelope("blocked",error="role_denied")
            profile=req.get("profile")
            private_visual=profile in self.profile_visual
            if profile!="standard" and not private_visual:
                return envelope("blocked",profile if profile in ("private","tor") else "standard",error="profile_not_admitted")
            if private_visual:
                p=Principal(row["user"],row["chat"],("standard",)+self.profile_search)
            if action=="image_preview":
                if (set(req)!={"profile","url"} or not re.fullmatch(r"family_[0-9a-f]{64}",p.user)
                        or not re.fullmatch(r"browser_[0-9a-f]{32}",p.chat)):
                    return envelope("blocked",profile,error="role_denied")
                url=public_image_url(req["url"])
                with self.gateway._reserve_thumbnail() as reserved:
                    if not reserved:
                        return envelope("busy",profile,error="search_busy")
                    if not self.gateway.admit(p):
                        return envelope("blocked",profile,error="rate_limited")
                    result=self.gateway.backend({"operation":"image_preview_live","profile":profile,"url":url})
                if result.get("status")!="ok":
                    return envelope("unavailable",profile,error=str(result.get("error","image_acquisition"))[:100])
                if result.get("profile")!=profile or result.get("mime") not in ("image/jpeg","image/png","image/webp"):
                    raise ValueError("invalid_preview")
                raw=base64.b64decode(result["data_b64"],validate=True)
                preview=base64.b64decode(result["preview_b64"],validate=True)
                if not 1<=len(raw)<=2*1024*1024 or not 1<=len(preview)<=140*1024 or not preview.startswith(b"\xff\xd8") or not preview.endswith(b"\xff\xd9"):
                    raise ValueError("invalid_preview")
                handle=self.vault.add(p,profile,result["mime"],raw)
                return envelope("ok",profile)|{"attachment_id":handle,"preview_b64":result["preview_b64"],"ttl_seconds":600}
            if action=="attachment_add":
                if set(req)!={"profile","mime","data_b64"}:
                    raise ValueError("invalid_fields")
                if private_visual and req["mime"] not in ("image/jpeg","image/png","image/webp"):
                    return envelope("blocked",profile,error="profile_not_admitted")
                value=req["data_b64"]
                if not isinstance(value,str) or not 1<=len(value)<=4*((MAX_INPUT+2)//3):
                    raise ValueError("attachment_size")
                data=base64.b64decode(value,validate=True)
                handle=self.vault.add(p,profile,req["mime"],data)
                return envelope("ok",profile)|{"attachment_id":handle,"ttl_seconds":600}
            if action=="attachment_grant":
                if set(req) not in ({"profile","attachment_id","mode","providers"},
                                     {"profile","attachment_id","mode","providers","crop"}):
                    raise ValueError("invalid_fields")
                if not admitted_visual(req["mode"],req["providers"]):
                    return envelope("unsupported",error="provider_not_admitted")
                grant=self.vault.grant(p,req["attachment_id"],profile,req["mode"],req["providers"],req.get("crop"),profile_visual=private_visual)
                return envelope("ok",profile)|{"consent_id":grant,"ttl_seconds":120,"one_use":True}
            if action=="url_grant":
                if set(req) not in ({"profile","url","mode","providers"},
                                    {"profile","url","mode","providers","crop"}):
                    raise ValueError("invalid_fields")
                if not admitted_visual(req["mode"],req["providers"]):
                    return envelope("unsupported",error="provider_not_admitted")
                grant=self.vault.grant_url(p,req["url"],profile,req["mode"],req["providers"],req.get("crop"),profile_visual=private_visual)
                return envelope("ok",profile)|{"consent_id":grant,"ttl_seconds":120,"one_use":True}
            if action=="attachment_remove":
                if set(req)!={"profile","attachment_id"}:
                    raise ValueError("invalid_fields")
                self.vault.remove(p,req["attachment_id"],profile)
                return envelope("ok",profile)
            return envelope("blocked",error="role_denied")
        except (ContractError,ValueError,TypeError,KeyError,binascii.Error,RecursionError):
            requested=row.get("request",{}).get("profile") if isinstance(row,dict) and isinstance(row.get("request"),dict) else None
            return envelope("invalid_request",requested if requested in ("standard","private","tor") else "standard",error="request_denied")

def serve(listener,roles,handler,*,reply_limit=MAX_REPLY,prune=None,stop=None):
    if listener.family!=socket.AF_UNIX or not listener.getsockopt(socket.SOL_SOCKET,socket.SO_ACCEPTCONN):
        raise ValueError("invalid_listener")
    listener.settimeout(1)
    # Sequential, bounded memory and no unbounded worker queue. Active
    # backend can delay other requests; client waits are bounded separately.
    while stop is None or not stop.is_set():
        if prune is not None:
            prune()
        try:
            conn,_=listener.accept()
        except TimeoutError:
            continue
        with conn:
            serve_connection(conn,roles,handler,request_limit=MAX_REQUEST,reply_limit=reply_limit)

class LocalClient:
    """Trusted application adapter, NOT a model-facing constructor."""
    def __init__(self,path,*,server_uid=0):
        self.path=path
        self.server_uid=server_uid

    def request(self,user,chat,action,request):
        # The application supplies user/chat independently of model args.
        Principal(user,chat)
        return exchange(self.path,{"action":action,"user":user,"chat":chat,"request":request},
                        expected_uid=self.server_uid,reply_limit=MAX_RESPONSE,wait=365)

    def search_web(self,user,chat,arguments):
        return self.request(user,chat,"execute",arguments)

    def add_attachment(self,user,chat,mime,data):
        if type(data) is not bytes or not 1<=len(data)<=MAX_INPUT:
            raise ValueError("attachment_size")
        return self.request(user,chat,"attachment_add",{"profile":"standard","mime":mime,
                                "data_b64":base64.b64encode(data).decode("ascii")})

    def grant_visual(self,user,chat,attachment_id,mode,providers,crop=None):
        req={"profile":"standard","attachment_id":attachment_id,"mode":mode,"providers":providers}
        if crop is not None:
            req["crop"]=crop
        return self.request(user,chat,"attachment_grant",req)

    def remove_attachment(self,user,chat,attachment_id):
        return self.request(user,chat,"attachment_remove",{"profile":"standard","attachment_id":attachment_id})

"""Opt-in thumbnail scheduling candidate. No listener or background queue.

The authenticated adapter must construct Principal and supply a nonblocking
reservation for the existing C005 worker lane. Cache hits do not enter it.
There is no cross-profile or cross-chat reuse and no retry on busy/failure.
"""
from collections import OrderedDict,deque
import base64
import hashlib
import threading
import time
from .gateway_contract import Principal
from .thumbnail import signed_thumbnail_url,render_signed_thumbnail,MAX_JPEG

MAX_ENTRIES=64
MAX_BYTES=2*1024*1024
WINDOW=60
GLOBAL=12
PER_USER=6
MAX_USERS=64

class ThumbnailBudget:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.lock=threading.Lock()
        self.entries=OrderedDict()
        self.bytes=0
        self.calls=deque()
        self.users={}
        self.active=False

    def _remove(self,key):
        row=self.entries.pop(key,None)
        if row is not None:
            self.bytes-=len(row[1])

    def _prune(self,now):
        for key,(expires,_) in list(self.entries.items()):
            if expires<=now:
                self._remove(key)
        while self.calls and self.calls[0]<=now-WINDOW:
            self.calls.popleft()
        for user,calls in list(self.users.items()):
            while calls and calls[0]<=now-WINDOW:
                calls.popleft()
            if not calls:
                del self.users[user]

    def request(self,principal,query,secret,network,offline,reserve):
        return self._request(principal,query,secret,lambda url:render_signed_thumbnail(query,secret,network,offline),reserve)

    def request_backend(self,principal,query,secret,backend,reserve):
        def render(url):
            row=backend({"operation":"thumbnail_live","profile":"standard","url":url})
            if not isinstance(row,dict):
                return {"status":"unavailable","error":"thumbnail_backend_reply"}
            if row.get("status")!="ok":
                status=row.get("status")
                error=row.get("error")
                allowed={"thumbnail_not_admitted","thumbnail_acquisition","thumbnail_normalization","thumbnail_failed","c005_busy","operator_review_required","backend_revision_denied"}
                return {"status":status if status in ("unavailable","rate_limited","blocked") else "unavailable",
                        "error":error if isinstance(error,str) and error in allowed else "thumbnail_backend_refusal"}
            encoded=row.get("data_b64")
            if not isinstance(encoded,str) or not 1<=len(encoded)<=4*((MAX_JPEG+2)//3) or row.get("mime")!="image/jpeg":
                return {"status":"unavailable","error":"thumbnail_backend_reply"}
            data=base64.b64decode(encoded,validate=True)
            if not 1<=len(data)<=MAX_JPEG or type(row.get("bytes")) is not int or row["bytes"]!=len(data) or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
                return {"status":"unavailable","error":"thumbnail_backend_reply"}
            ttl=row.get("cache_ttl_seconds",0)
            return {"status":"ok","mime":"image/jpeg","data":data,"bytes":len(data),"cache_ttl_seconds":min(60,max(0,ttl)) if type(ttl) is int else 0}
        return self._request(principal,query,secret,render,reserve)

    def _request(self,principal,query,secret,render,reserve):
        if not isinstance(principal,Principal) or "standard" not in principal.profiles:
            return {"status":"blocked","error":"thumbnail_not_admitted"}
        try:
            url=signed_thumbnail_url(query,secret)
        except (ValueError,TypeError,UnicodeError):
            return {"status":"blocked","error":"thumbnail_not_admitted"}
        key=(principal.user,principal.chat,"standard",hashlib.sha256(url.encode()).digest())
        user=principal.user
        with self.lock:
            now=self.clock()
            self._prune(now)
            row=self.entries.get(key)
            if row:
                self.entries.move_to_end(key)
                return {"status":"ok","mime":"image/jpeg","data":row[1],"bytes":len(row[1]),
                        "cache_hit":True,"cache_ttl_seconds":max(0,int(row[0]-now))}
            if self.active:
                return {"status":"rate_limited","error":"thumbnail_busy"}
            if len(self.calls)>=GLOBAL or len(self.users.get(user,()))>=PER_USER or (user not in self.users and len(self.users)>=MAX_USERS):
                return {"status":"rate_limited","error":"thumbnail_budget"}
            self.active=True
        try:
            # Must be an immediate reservation, not waiting on the C005 lock.
            # The caller owns the shared lane and release semantics.
            with reserve() as granted:
                if granted is not True:
                    return {"status":"rate_limited","error":"thumbnail_worker_busy"}
                with self.lock:
                    now=self.clock()
                    self._prune(now)
                    self.calls.append(now)
                    self.users.setdefault(user,deque()).append(now)
                result=render(url)
            if result.get("status")!="ok":
                return result
            ttl=result.get("cache_ttl_seconds",0)
            data=result["data"]
            with self.lock:
                # Deduct execution time from origin freshness rather than
                # extending the lifetime while the worker was running.
                now2=self.clock()
                ttl=max(0,min(60,int(ttl-(now2-now))))
                self._prune(now2)
                if ttl>0 and type(data) is bytes and 0<len(data)<=MAX_JPEG:
                    self._remove(key)
                    while self.entries and (len(self.entries)>=MAX_ENTRIES or self.bytes+len(data)>MAX_BYTES):
                        self._remove(next(iter(self.entries)))
                    self.entries[key]=(now2+ttl,data)
                    self.bytes+=len(data)
            return result|{"cache_hit":False,"cache_ttl_seconds":ttl}
        except (RuntimeError,OSError,ValueError,TypeError,KeyError):
            return {"status":"unavailable","error":"thumbnail_worker_failed"}
        finally:
            with self.lock:
                self.active=False

"""Bounded same-chat application snapshots, never a shared HTTP proxy cache.
No persistence, raw attachments, cross-profile reuse, stale fallback or network.
C005 must supply an explicit positive origin freshness hint before a
fetch snapshot is retained. Older C005 replies are deliberately not cached.
"""
from collections import OrderedDict
import json
import re
import threading
import time

MAX_ENTRIES=64
MAX_BYTES=8*1024*1024
MAX_ENTRY=1024*1024
TTL={"fetch":120,"search":30,"quick_lookup":120}
SNAPSHOT_CHARS=160000

class ReadingCache:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.lock=threading.RLock()
        self.entries=OrderedDict()
        self.bytes=0

    def _remove(self,key):
        row=self.entries.pop(key,None)
        if row:
            self.bytes-=len(row[1])

    def prune(self):
        with self.lock:
            now=self.clock()
            for key,(expires,raw) in list(self.entries.items()):
                if expires<=now:
                    self._remove(key)

    def get(self,key):
        result,_=self.get_with_ttl(key)
        return result

    def get_with_ttl(self,key):
        with self.lock:
            self.prune()
            row=self.entries.get(key)
            if row is None:
                return None,0
            self.entries.move_to_end(key)
            return json.loads(row[1]),max(0,int(row[0]-self.clock()))

    def remove(self,key):
        with self.lock:
            self._remove(key)

    def put(self,key,value,ttl):
        raw=json.dumps(value,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8")
        if len(raw)>MAX_ENTRY:
            return False
        with self.lock:
            self.prune()
            self._remove(key)
            while self.entries and (len(self.entries)>=MAX_ENTRIES or self.bytes+len(raw)>MAX_BYTES):
                self._remove(next(iter(self.entries)))
            self.entries[key]=(self.clock()+ttl,raw)
            self.bytes+=len(raw)
        return True

def cache_key(principal,plan):
    op=plan["operation"]
    if op not in TTL:
        return None
    params={k:v for k,v in plan.items() if k not in ("refresh","offset","section")}
    if op=="fetch":
        params.pop("max_chars",None)
    return (principal.user,principal.chat,plan["profile"],
            json.dumps(params,sort_keys=True,ensure_ascii=True,separators=(",",":")))

def cacheable(op,row):
    if (row.get("status")!="ok" and not (op=="quick_lookup" and (row.get("status")=="ambiguous" or (row.get("status")=="partial" and row.get("lookup_mode")=="fast_preview")))) or (row.get("profile")!="standard" and not (op=="fetch" and row.get("profile") in ("private","tor"))):
        return False
    if op=="fetch":
        ttl=row.get("cache_ttl_seconds")
        return (type(ttl) is int and 0<ttl<=120 and isinstance(row.get("markdown"),str)
                and bool(row["markdown"].strip()) and not row.get("warnings"))
    return bool(row.get("results" if op=="search" else "evidence"))

def document_window(snapshot,plan):
    """Character offsets index the same immutable bounded Markdown snapshot.
    Headings are literal case-insensitive matches, not user regexes.
    """
    out=dict(snapshot)
    text=out.get("markdown")
    if not isinstance(text,str):
        return out
    total=len(text)
    source_truncated=out.get("truncated") is True
    start=plan.get("offset",0)
    end=total
    section=plan.get("section")
    out.update(snapshot_chars=total,snapshot_truncated=source_truncated)
    if section is not None:
        headings=list(re.finditer(r"(?m)^(#{1,6})[ \t]+([^\n]+)$",text))
        needle=" ".join(section.casefold().split())
        normalized=lambda m:" ".join(m.group(2).casefold().split())
        matches=[m for m in headings if normalized(m)==needle]
        if not matches:
            matches=[m for m in headings if needle in normalized(m)]
        if len(matches)!=1:
            out.update(status="ambiguous" if matches else "insufficient",
                       error="section_ambiguous" if matches else "section_not_in_snapshot",
                       markdown="",truncated=source_truncated,
                       section_candidates=[{"heading":m.group(2)[:200],"offset":m.start()} for m in matches[:12]])
            return out
        match=matches[0]
        start=match.start()
        end=next((m.start() for m in headings if m.start()>start and len(m.group(1))<=len(match.group(1))),total)
    if start>=total and start:
        out.update(status="insufficient",error="offset_outside_snapshot",markdown="",truncated=source_truncated)
        return out
    stop=min(end,start+plan["max_chars"])
    # ASCII-escaped JSON can be up to 12 bytes/code point. Fit a bounded
    # page to the existing wire limit without losing continuation offsets.
    overhead=len(json.dumps(dict(out,markdown=""),ensure_ascii=True,separators=(",",":")).encode())
    allowance=240*1024-overhead-2048
    if allowance<=0:
        out.update(status="unavailable",error="response_budget",markdown="")
        return out
    def encoded_size(n):
        return len(json.dumps(text[start:n],ensure_ascii=True).encode())
    if encoded_size(stop)>allowance:
        lo,hi=start,stop
        while lo<hi:
            mid=(lo+hi+1)//2
            if encoded_size(mid)<=allowance:
                lo=mid
            else:
                hi=mid-1
        stop=lo
    if stop<end:
        point=text.rfind("\n",start,stop)
        if point>=start+int(plan["max_chars"]*.8):
            stop=point+1
    out.update(markdown=text[start:stop],offset=start,returned_chars=stop-start,
               truncated=source_truncated or stop<end)
    if stop<end:
        out["next_offset"]=stop
    else:
        out.pop("next_offset",None)
    return out

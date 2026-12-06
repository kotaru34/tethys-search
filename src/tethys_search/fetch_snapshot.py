"""Immutable upstream EasyList/EasyPrivacy domain-only subset.
No full ABP engine, cosmetic syntax, regex rules, or per-request updates.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess

REVISION="7b802008705e6f736f60815805828d766408ec6f"
SOURCES={
    "easylist/easylist_adservers.txt":"8c44e3c23fd3f7fc857c74d722051492c2e21aa4",
    "easyprivacy/easyprivacy_trackingservers.txt":"db0e0f07e684dd67a0f2ccd2e98d0ad85f52db75",
}
RULE=re.compile(r"\|\|([a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?)\^\Z")
MAX_SOURCE=16*1024*1024

def domains(raw):
    out=set()
    for line in raw.decode("utf-8").splitlines():
        m=RULE.fullmatch(line.strip().lower())
        if not m:
            continue
        name=m.group(1)
        if "." in name and not name.split(".")[-1].isdigit() and all(
            1<=len(x)<=63 and not x.startswith("-") and not x.endswith("-") for x in name.split(".")):
            out.add(name)
    return out

def download_snapshot():
    all_domains=set()
    evidence=[]
    for path,blob in SOURCES.items():
        url=f"https://raw.githubusercontent.com/easylist/easylist/{REVISION}/{path}"
        p=subprocess.run(["curl","-q","--silent","--show-error","--fail","--noproxy","*","--proxy","",
                          "--proto","=https","--max-time","60","--max-filesize",str(MAX_SOURCE),url],
                         stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=65)
        if p.returncode or not 1<=len(p.stdout)<=MAX_SOURCE:
            raise RuntimeError("pinned filter download failed")
        actual=hashlib.sha1(b"blob "+str(len(p.stdout)).encode()+b"\0"+p.stdout).hexdigest()
        if actual!=blob:
            raise RuntimeError("pinned filter Git blob hash differs")
        found=domains(p.stdout)
        if not found:
            raise RuntimeError("pinned filter source has no plain domain rules")
        all_domains.update(found)
        evidence.append({"path":path,"blob":blob,"sha256":hashlib.sha256(p.stdout).hexdigest(),"domains":len(found)})
    if len(all_domains)<1000:
        raise RuntimeError("pinned combined filter snapshot unexpectedly small")
    return {"revision":REVISION,"sources":evidence,"domains":sorted(all_domains)}

def load_snapshot(path):
    raw=Path(path).read_bytes()
    if len(raw)>MAX_SOURCE:
        raise RuntimeError("filter snapshot exceeds limit")
    obj=json.loads(raw)
    if obj.get("revision")!=REVISION or not isinstance(obj.get("domains"),list) or not 100<=len(obj["domains"])<=500000:
        raise RuntimeError("invalid pinned filter snapshot")
    return frozenset(obj["domains"])

def suffix_match(host,values):
    labels=host.split(".")
    return any(".".join(labels[i:]) in values for i in range(len(labels)-1))

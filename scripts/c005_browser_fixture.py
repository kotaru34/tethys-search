#!/usr/bin/env python3
"""Real systemd offline Chromium + Unix broker fixture, no real web requests."""
import json
import os
import grp
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from tethys_search.fetch_broker import Broker
from tethys_search.fetch_transport import Transport,Reply
from tethys_search.fetch_policy import FetchError
from tethys_search.fetch_snapshot import download_snapshot
from playwright.sync_api import sync_playwright
from c005 import COMMON

HTML=b"""<!doctype html><html><head><title>C005 fixture</title></head><body>
<main><h1>Fixture</h1><p id="out">Loading</p></main>
<script src="/app.js"></script>
<script src="https://doubleclick.net/ads.js"></script>
<script src="http://127.0.0.1/secret"></script>
<script src="/redirect.js"></script>
<img src="/large.png">
<script>fetch('/write',{method:'POST',body:'blocked'}).catch(()=>{});</script>
</body></html>"""
SCRIPT=b"document.querySelector('#out').textContent='C005-DYNAMIC-OK: JavaScript loaded through the broker, never directly from Chromium.';"
class SyntheticTransport(Transport):
    def __init__(self):
        super().__init__("standard","9.9.9.9")
        self.requested=[]
    def once(self,t,method="GET",limit=0):
        self.budget.request()
        self.requested.append(t.url)
        if t.url=="https://example.com/":
            return Reply(t.url,200,{"content-type":"text/html; charset=utf-8"},HTML)
        if t.url=="https://example.com/app.js":
            return Reply(t.url,200,{"content-type":"application/javascript"},SCRIPT)
        if t.url=="https://example.com/redirect.js":
            return Reply(t.url,302,{"location":"https://127.0.0.1/"} ,b"")
        raise AssertionError("unexpected fixture request")

def run(*a,timeout=60,**kw):
    return sp.run(a,check=True,timeout=timeout,stdout=sp.PIPE,stderr=sp.PIPE,**kw)

def main():
    assert os.geteuid()==0
    # Public immutable filter sources are setup inputs only; no page content is fetched.
    snap=download_snapshot()
    assert len(snap["domains"])>=1000
    with tempfile.TemporaryDirectory(prefix="c005-fixture-",dir="/run") as tmp:
        path=Path(tmp)
        gid=grp.getgrnam("nogroup").gr_gid
        os.chown(path,0,gid);path.chmod(0o750)
        shutil.copytree(ROOT/"src",path/"src")
        for d in (path/"src",path/"src/tethys_search"):
            d.chmod(0o755)
        for f in (path/"src/tethys_search").glob("*.py"):
            f.chmod(0o644)
        sock=path/"broker.sock"
        transport=SyntheticTransport()
        with Broker(sock,transport) as broker:
            os.chown(sock,0,gid);sock.chmod(0o660)
            thread=threading.Thread(target=broker.serve_forever,daemon=True);thread.start()
            name=path.name+"-job"
            try:
                with sync_playwright() as pw:
                    chromium=pw.chromium.executable_path
                assert Path(chromium).is_file()
                props=COMMON+["DynamicUser=yes","SupplementaryGroups=nogroup","PrivateNetwork=yes",
                       "RuntimeDirectory="+name,"RuntimeDirectoryMode=0700","MemoryMax=768M","TasksMax=192",
                       "CPUQuota=150%","RuntimeMaxSec=95","RestrictAddressFamilies=AF_UNIX AF_INET AF_NETLINK"]
                props=[x+" -/run/netns" if x.startswith("InaccessiblePaths=") else x for x in props]
                cmd=["systemd-run","--quiet","--collect","--wait","--pipe","--unit="+name,"--service-type=exec",
                     "--setenv=PYTHONPATH="+str(path/"src"),"--setenv=HOME=/run/"+name,
                     "--setenv=XDG_CACHE_HOME=/run/"+name+"/cache","--setenv=PLAYWRIGHT_BROWSERS_PATH="+os.environ["PLAYWRIGHT_BROWSERS_PATH"]]
                cmd+=["--property="+x for x in props]
                cmd += [sys.executable,"-m","tethys_search.fetch_job",str(sock),chromium]
                p=sp.run(cmd,input=json.dumps({"profile":"standard","mode":"rendered","url":"https://example.com/"}).encode(),
                         stdout=sp.PIPE,stderr=sp.PIPE,timeout=110)
                if p.returncode:
                    raise RuntimeError("offline fixture systemd job failed: "+p.stderr.decode(errors="replace")[-2000:])
                result=json.loads(p.stdout)
                if result.get("status")!="ok":
                    raise RuntimeError("offline fixture failed: "+json.dumps({k:v for k,v in result.items() if k not in ("markdown","url")}))
                assert "C005-DYNAMIC-OK" in result["markdown"]
                assert any(x["url"]=="https://example.com/large.png" and not x["verified"] for x in result["media_assets"])
                assert "https://example.com/large.png" not in transport.requested
                assert result["render"]["sandbox"]["seccomp"] and result["render"]["sandbox"]["namespace_or_suid"]
                reasons=result["render"]["blocked_by_reason"]
                assert reasons.get("tracker_domain",0)>=1 and reasons.get("destination_blocked",0)>=1
                assert reasons.get("method_blocked",0)>=1 and reasons.get("media_budget",0)>=1
                assert not any("doubleclick" in u or "127.0.0.1" in u or "/write" in u for u in transport.requested)
                print(json.dumps({"status":"passed","real_systemd_private_network":True,"sandbox_verified":True,
                    "real_chromium_js":True,"unix_broker":True,"unix_group_access":True,"ssrf_subresources":True,"adblock":True,
                    "post_blocked":True,"media_blocked":True,"filter_domains":len(snap["domains"])}))
            finally:
                broker.shutdown();thread.join(timeout=5)
                sp.run(["systemctl","stop",name+".service"],stdout=sp.DEVNULL,stderr=sp.DEVNULL)

if __name__=="__main__":
    main()

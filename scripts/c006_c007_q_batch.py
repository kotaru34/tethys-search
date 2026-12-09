#!/usr/bin/env python3
"""One temporary Standard trial on the Search VM; no persistent deployment.
Run root-owned separate checkout, never update installed runtime trees.
Fixed public text/HTML and licensed public photo. No user payloads.
"""
import argparse
import contextlib
import json
import os
import re
from pathlib import Path
import secrets
import signal
import subprocess as sp
import sys
import tempfile
import time
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parents[1]
CANDIDATE=Path("/opt/tethys-search-q")
sys.path.insert(0,str(ROOT/"src"))
sys.path.append(str(ROOT/"tests"))
import c006_c007 as operator
from tethys_quality.policy import POOLS,NATIVE,trial_settings,EXPERIMENTS
from tethys_quality.measure import query_batch,assess,CASES
from smoke_searxng import request as baseline_request

IMAGE_PROBE="""import json,sys,urllib.request,urllib.parse,base64
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
row=json.load(sys.stdin)
req=urllib.request.Request('http://127.0.0.1:8080'+row['path'],
    data=urllib.parse.urlencode(row['fields']).encode() if row['fields'] is not None else None)
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
with opener.open(req,timeout=row['timeout']) as r:
    raw=r.read(4194305)
    if len(raw)>4194304: raise ValueError('response_budget')
    print(json.dumps({'status':r.status,'mime':r.headers.get_content_type(),'body':base64.b64encode(raw).decode('ascii')}))
"""

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def call(*args,timeout=30,data=None,check=True):
    p=sp.run(args,input=data,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    if check:
        require(p.returncode==0,"command_failed_"+Path(args[0]).name)
    return p

def out(*args,timeout=30):
    return call(*args,timeout=timeout).stdout.decode().strip()

def listeners():
    return sorted(x.split()[3] for x in out("ss","-H","-ltn").splitlines() if len(x.split())>=5)

def verify_c005():
    reply=json.loads(out("/usr/bin/python3","-B",str(operator.C005_ROOT/"scripts/c005.py"),"verify",timeout=60))
    return reply.get("status")=="local_fetch_ready_external_gates_pending"

def trusted_candidate(revision):
    require(os.geteuid()==0 and ROOT==CANDIDATE,"candidate_checkout_required")
    require(operator.git(ROOT,"rev-parse","HEAD")==revision,"revision_mismatch")
    for p in (ROOT,ROOT/".git",ROOT/"scripts",ROOT/"src",ROOT/"tests",ROOT/"src/tethys_quality"):
        operator.trusted(p,True)
    # The previously accepted helper is reused with this separate checkout.
    # Its preflight ensures no C005 code or runtime has changed.
    operator.ROOT=ROOT
    operator.preflight()
    require(verify_c005(),"c005_before")
    return operator.c

def diagnostic_indicators(raw):
    fixed={"qwant_network_missing":r"KeyError: [\x27\x22]qwant[\x27\x22]",
           "missing_network_or_setting":r"\bKeyError:", "engine_import_error":r"\b(?:ModuleNotFoundError|ImportError):",
           "config_error":r"\b(?:ValueError|TypeError|ValidationError|YAMLError|ParserError):",
           "permission_denied":r"\b(?:PermissionError|Permission denied)",
           "address_in_use":r"Address already in use","out_of_memory":r"(?:MemoryError|Out of memory)",
           "traceback":r"Traceback \(most recent call last\)"}
    return sorted(k for k,p in fixed.items() if re.search(p,raw))

class Trial:
    def __init__(self,c,tmp,settings_factory=trial_settings):
        self.c=c
        self.settings_factory=settings_factory
        self.tmp=Path(tmp)
        self.name="tethys-q-trial-"+secrets.token_hex(8)
        self.tag=secrets.token_hex(16)
        self.created=False
        self.id=None
        self.python=None
        self.network=None
        self.readiness={"attempts":0,"last_http_status":None,"last_is_html":False,"last_expected_title":False}
    def inspect(self):
        rows=json.loads(out("docker","inspect",self.name))
        require(len(rows)==1 and rows[0]["Config"]["Labels"].get("org.tethys.quality-trial")==self.tag,"trial_ownership")
        return rows[0]
    def start(self):
        c=self.c
        _,cid,_=c.c004_state()
        require(c.mem_available()>=1800,"insufficient_trial_ram")
        core=json.loads(out("docker","inspect",cid))[0]
        networks=core["NetworkSettings"]["Networks"]
        require(len(networks)==1,"standard_network_inventory")
        self.network=next(iter(networks))
        net=json.loads(out("docker","network","inspect",self.network))[0]
        require(net.get("Driver")=="bridge" and net.get("EnableIPv6") is False,"standard_ipv4_bridge_required")
        image=c.base.image_ref()
        require(core["Config"]["Image"]==image,"pinned_core_image")
        conf=self.tmp/"config"
        conf.mkdir(mode=0o755)
        conf.chmod(0o755)
        path=conf/"settings.yml"
        path.write_text(json.dumps(self.settings_factory(secrets.token_hex(32)),ensure_ascii=False))
        path.chmod(0o600)
        # Reuse the already loaded image, existing Standard network, normal
        # entrypoint, fresh local cache. No published port or shared secret.
        # The candidate is never routed through production nginx.
        self.created=True
        self.id=out("docker","run","-d","--pull","never","--name",self.name,
            "--label","org.tethys.quality-trial="+self.tag,"--network",self.network,
            "--memory","1024m","--memory-swap","1024m","--cpus","1.5","--pids-limit","192",
            "--log-driver","local","--log-opt","max-size=1m","--log-opt","max-file=2","--env","SEARXNG_BIND_ADDRESS=127.0.0.1",
            "--env","SEARXNG_PORT=8080","--mount","type=bind,src="+str(conf)+",dst=/etc/searxng",
            image,timeout=60)
        row=self.inspect()
        require(row["Image"]==core["Image"],"trial_image_or_state")
        require(row["State"]["Running"],"trial_exited_before_ready")
        require(set(row["NetworkSettings"]["Networks"])=={self.network} and
                not any(row["NetworkSettings"]["Ports"].values()) and
                not row["HostConfig"]["Privileged"],"trial_network_or_ports")
        self.python=out("docker","exec",self.name,"/bin/sh","-c","command -v python3 || command -v python")
        require(self.python.startswith("/"),"trial_python")
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            require(self.inspect()["State"]["Running"],"trial_exited_before_ready")
            self.readiness["attempts"]+=1
            try:
                status,mime,body=self.request("/",timeout=4)
                self.readiness.update(last_http_status=status,last_is_html=mime=="text/html",last_expected_title=b"Tethys Search Quality Trial" in body)
                if status==200 and self.readiness["last_is_html"] and self.readiness["last_expected_title"]:
                    return
            except (OSError,ValueError,RuntimeError,sp.TimeoutExpired):
                pass
            time.sleep(2)
        raise RuntimeError("trial_html_readiness")
    def request(self,path,fields=None,*,timeout=25):
        require(path in ("/","/config","/search","/preferences"),"trial_path")
        payload=json.dumps({"path":path,"fields":fields,"timeout":timeout},ensure_ascii=True).encode()
        try:
            raw=call("docker","exec","-i",self.name,self.python,"-c",IMAGE_PROBE,data=payload,timeout=timeout+8).stdout
        except (RuntimeError,sp.TimeoutExpired):
            raise OSError("trial_request_failed") from None
        require(len(raw)<=6*1024*1024,"trial_response_budget")
        import base64
        r=json.loads(raw)
        return r["status"],r["mime"],base64.b64decode(r["body"],validate=True)
    def diagnostics(self):
        """Fixed diagnostic vocabulary only, never raw logs/env/config."""
        info=dict(self.readiness)
        try:
            st=self.inspect()["State"]
            info.update(running=st["Running"],oom_killed=st["OOMKilled"],exit_code=st["ExitCode"])
            logs=call("docker","logs","--tail","100",self.name,check=False,timeout=10)
            raw=(logs.stdout+logs.stderr)[-262144:].decode("utf-8","replace")
            info.update(log_indicators=diagnostic_indicators(raw),logs_available=logs.returncode==0)
        except (RuntimeError,OSError,ValueError,sp.TimeoutExpired,KeyError):
            info["diagnostic_unavailable"]=True
        return info

    def stop(self):
        if not self.created:
            return True
        p=call("docker","inspect",self.name,check=False)
        if p.returncode:
            # Distinguish disappeared container from daemon error.
            require(call("docker","info",check=False,timeout=20).returncode==0,"docker_cleanup_unconfirmed")
            return True
        row=json.loads(p.stdout)[0]
        require(row["Config"]["Labels"].get("org.tethys.quality-trial")==self.tag,"trial_ownership")
        require(self.id is None or row["Id"]==self.id,"trial_id_changed")
        call("docker","rm","-f",self.name,timeout=40)
        return call("docker","inspect",self.name,check=False).returncode!=0

class BrowserMarkup(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms=0
        self.inputs=set()
        self.category_inputs=set()
        self.external_media=0
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="form" and (a.get("method") or "").lower()=="post":
            self.forms+=1
        if tag in ("input","select","button"):
            name=a.get("name") or ""
            self.inputs.add(name)
            if name.startswith("category_"):
                self.category_inputs.add(name.removeprefix("category_"))
        if tag in ("img","script","iframe","video","audio","source","link"):
            src=a.get("src") or a.get("href") or ""
            if src.startswith(("http://","https://","//")):
                self.external_media+=1

def browser_checks(trial,config):
    names={x["name"]:x for x in config["engines"] if isinstance(x,dict) and isinstance(x.get("name"),str)}
    active={name for name,x in names.items() if x.get("enabled") is True}
    memberships={cat:{name for name,x in names.items() if cat in x.get("categories",[]) and name in active} for cat in NATIVE.values()}
    checks={"native_pool_parity":all(set(POOLS[k])==memberships[v] for k,v in NATIVE.items()),
            "experiments_opt_in":all(e in names and e not in active for e in EXPERIMENTS),
            "no_unexpected_default_engines":active<=set(e for pool in POOLS.values() for e in pool)|{"arxiv","openstreetmap","bing news","duckduckgo news"},
            "search_categories_present":set(NATIVE.values())<=set(config.get("categories",[]))}
    code,mime,body=trial.request("/",timeout=10)
    parser=BrowserMarkup()
    parser.feed(body.decode("utf-8","replace"))
    checks["browser_home"]=code==200 and mime=="text/html" and parser.forms>0 and "q" in parser.inputs
    # Native HTML and API use the same configured engine policy. No
    # browser resource loads or external image preview requests are made.
    page=BrowserMarkup()
    try:
        code,mime,body=trial.request("/search",{"q":"FRRouting BGP configuration documentation","categories":"it","language":"en","format":"html"},timeout=25)
        page.feed(body.decode("utf-8","replace"))
        checks["browser_search_html"]=code==200 and mime=="text/html"
    except (OSError,ValueError,RuntimeError):
        checks["browser_search_html"]=False
    return checks,{"active_engine_count":len(active),"home_external_media_tags":parser.external_media,
                   "search_external_media_tags":page.external_media,
                   "category_memberships":{k:sorted(v) for k,v in memberships.items()},
                   "loaded_engines":sorted(names)}

def quick_lookup(trial,c):
    from tethys_quality.api import execute
    args={"operation":"quick_lookup","query":"FreeBSD","category":"wiki","language":"en","max_chars":1200,"fetch_top":0}
    def brief(r):
        return {k:r[k] for k in ("status","search_sources","structured_sources","fetched_documents","search_status","error") if k in r}|{
            "evidence":len(r.get("evidence",[])),
            "evidence_chars":sum(len(x.get("excerpt","")) for x in r.get("evidence",[]))}
    first=execute(trial.request,args)
    def fetch(url):
        with c.lock():
            return c.job_run({"url":url,"profile":"standard","mode":"documentation","max_chars":16000})
    # Explicit second experiment, not a retry of a provider refusal.
    if first.get("search_status")=="ok":
        second=execute(trial.request,args|{"fetch_top":1},fetch_document=fetch)
    else:
        second={"status":"not_requested_after_partial_or_failed_search"}
    return {"without_fetch":brief(first),"with_fetch":brief(second)}

def lens_probe(c):
    # Uses existing C005 lock + UID guard and C006 offline normalization.
    # Only one provider and public, previously used licensed image.
    with c.lock():
        denied=[]
        for row in ({"profile":"private","consent":True},{"profile":"standard","consent":False}):
            try:
                operator.visual_search({"operation":"visual_search","providers":["google_lens"],"mode":"product","fixture":"nalgene_public",**row})
            except RuntimeError as exc:
                denied.append(str(exc)=="explicit_standard_provider_consent_required")
            else:
                denied.append(False)
        result=operator.visual_search({"operation":"visual_search","profile":"standard","providers":["google_lens"],
                   "mode":"product","fixture":"nalgene_public","consent":True,"crop":[240,405,480,955],"max_results":10})
        from tethys_quality.visual_discovery import suggestions
        market=suggestions("Nalgene wide mouth water bottle",result.get("matches",[])+result.get("source_evidence",[]))
        return {"negative_checks":all(denied),"status":result.get("status"),"error":result.get("error"),"market_queries":market,
                "providers":result.get("providers",[]),"acquisition":result.get("acquisition",[]),
                "matches":result.get("matches",[])[:5],"image_hints":result.get("image_hints",[])[:3],
                "identity_verified":False}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--public-lens",action="store_true",help="explicitly authorize one upload of the licensed public fixture")
    args=parser.parse_args()
    report={"checkpoint":"C008Q-Q01-Q08","revision":args.revision,"status":"candidate_batch_failed","checks":{},"probes":{}}
    checks=report["checks"]
    stage="preflight"
    c=None
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        c=trusted_candidate(args.revision)
        before=c.base.fingerprint()
        cid=c.base.inspect_core()
        tcp=listeners()
        checks["c005_before"]=True
        stage="trial"
        with tempfile.TemporaryDirectory(prefix="tethys-q-trial-",dir="/run") as tmp:
            # No new long-lived service; only this candidate's public probes.
            Path(tmp).chmod(0o755)
            trial=Trial(c,tmp)
            try:
                trial.start()
                checks["same_standard_exit"]=c.c4rt.container_exit(cid)==c.c4rt.container_exit(trial.name)
                require(checks["same_standard_exit"],"trial_exit_mismatch")
                code,mime,raw=trial.request("/config",timeout=10)
                require(code==200 and mime=="application/json","trial_config_response")
                config=json.loads(raw)
                stage="browser"
                browser,details=browser_checks(trial,config)
                report["probes"]["browser"]=details|{"checks":browser}
                checks["browser_no_unexpected_engines"]=browser["no_unexpected_default_engines"]
                require(checks["browser_no_unexpected_engines"],"browser_policy_mismatch")
                stage="quality"
                loaded=set(details["loaded_engines"])
                report["probes"]["quality"]=query_batch(baseline_request,trial.request,loaded)
                from tethys_quality.video import probe as video_probe
                report["probes"]["video"]=video_probe(trial.request,loaded)
                from tethys_quality.api import execute
                api=execute(trial.request,{"operation":"search","query":"FRRouting BGP","category":"tech","language":"en","max_results":5})
                report["probes"]["api"]={"status":api.get("status"),"returned_count":len(api.get("results",[])),"language":api.get("language")}
                checks["private_api_denied"]=execute(trial.request,{"operation":"search","profile":"private","query":"fixture"})["status"]=="blocked"
                stage="lookup"
                try:
                    report["probes"]["lookup"]=quick_lookup(trial,c)
                except (OSError,ValueError,RuntimeError,KeyError):
                    report["probes"]["lookup"]={"status":"unavailable","error":"lookup_probe_failed"}
            except (Exception,KeyboardInterrupt):
                report["probes"]["trial_diagnostics"]=trial.diagnostics()
                raise
            finally:
                checks["trial_removed"]=trial.stop()
        stage="lens"
        if args.public_lens:
            try:
                report["probes"]["lens"]=lens_probe(c)
                checks["lens_negative_checks"]=report["probes"]["lens"]["negative_checks"]
            except (OSError,ValueError,RuntimeError,sp.TimeoutExpired):
                report["probes"]["lens"]={"status":"unavailable","error":"lens_probe_failed_or_operator_busy"}
        else:
            report["probes"]["lens"]={"status":"not_requested"}
        stage="postflight"
        checks["standard_unchanged"]=c.base.inspect_core()==cid and c.base.fingerprint()==before
        checks["tcp_listeners_unchanged"]=listeners()==tcp
        checks["c005_after"]=verify_c005()
        checks["no_guard_retained"]=not c.guard_exists()
        report["status"]="candidate_batch_completed_review_required" if all(checks.values()) else "candidate_batch_failed"
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=stage,error_type=type(exc).__name__)
        # Only fixed codes; never print command stderr or raw config.
        known={"candidate_checkout_required","revision_mismatch","c005_before","insufficient_trial_ram","standard_network_inventory",
               "standard_ipv4_bridge_required","pinned_core_image","trial_network_or_ports","trial_html_readiness",
               "trial_exit_mismatch","browser_policy_mismatch","trial_ownership","trial_id_changed","docker_cleanup_unconfirmed","trial_exited_before_ready","trial_image_or_state","trial_python"}
        report["error"]=str(exc) if str(exc) in known else "candidate_stage_failed"
        if c is not None:
            try:
                checks["c005_after"]=verify_c005()
                if "standard_unchanged" not in checks and "before" in locals() and "cid" in locals():
                    checks["standard_unchanged"]=c.base.inspect_core()==cid and c.base.fingerprint()==before
                if "tcp" in locals():
                    checks["tcp_listeners_unchanged"]=listeners()==tcp
                checks["no_guard_retained"]=not c.guard_exists()
            except Exception:
                checks["c005_after"]=False
    print(json.dumps(report,ensure_ascii=False,sort_keys=True),flush=True)
    return 0 if report["status"]=="candidate_batch_completed_review_required" else 1

if __name__=="__main__":
    sys.exit(main())

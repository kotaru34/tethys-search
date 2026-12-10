#!/usr/bin/env python3
"""CI-only remote activation using the already running local fake-operator fixture.
Actual systemd, nginx, TLS, users and Unix sockets. Only production preflight,
C005 and firewall inventory are explicitly substituted, not the transaction.
"""
import base64
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import ssl
import threading
import os
from pathlib import Path
import pwd
import shutil
import subprocess as sp
import time
from unittest.mock import patch

import c003_config
import c006_c007_remote_install as remote
import c006_c007_gateway_install_fixture as local_fixture

SOURCE=Path(__file__).resolve().parents[1]
IP="10.231.254.10"
EDGE="10.231.254.11"
AI="10.231.254.12"
VALUES=(IP,EDGE,"family.example.org",AI)

def run(*args,data=None):
    return sp.check_output(args,input=data,stderr=sp.PIPE,timeout=45)

def exercise_cache_lifecycle():
    """Actual installed nginx/bridge/gateway lifecycle; fake operator only."""
    from c006_c007_smoke import pdf_fixture
    passwords=remote.credentials()
    ctx=ssl.create_default_context(cafile=str(remote.STATE/"ca.pem"))
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    user="fixture_q23"
    chat="fixture_cache"
    request={"operation":"quick_lookup","profile":"standard","category":"wiki",
             "query":"FreeBSD documentation","fetch_top":0,"max_chars":1000}
    row={"action":"execute","user":user,"chat":chat,"request":request}
    checks={}
    times={}
    # The preceding acceptance probe used the same ingress budget.
    time.sleep(5.2)
    last=time.monotonic()-5.2
    def call(role,body,*,paced=True):
        nonlocal last
        if paced:
            time.sleep(max(0,5.2-(time.monotonic()-last)))
            last=time.monotonic()
        auth=base64.b64encode(("c008-"+role+":"+passwords[role]).encode()).decode()
        path="/v1/tool" if role=="model" else "/v1/consent"
        start=time.monotonic()
        conn=http.client.HTTPSConnection(IP,18444,timeout=20,context=ctx,
                                         source_address=("127.0.0.1",0))
        try:
            conn.request("POST",path,body=remote.canonical(body),
                         headers={"Authorization":"Basic "+auth,
                                  "Content-Type":"application/json","Connection":"close"})
            response=conn.getresponse()
            raw=response.read(256*1024+1)
            if response.status!=200 or len(raw)>256*1024:
                raise RuntimeError("q23_http_status_or_budget_"+str(response.status))
            value=json.loads(raw)
            if not isinstance(value,dict):
                raise RuntimeError("q23_response_schema")
            return value,round((time.monotonic()-start)*1000)
        finally:
            conn.close()

    warm,times["warm"]=call("model",row)
    checks["fresh_warm"]=warm.get("status")=="ok" and warm.get("cache_hit") is False and bool(warm.get("evidence")) and bool(warm.get("retrieved_at")) and warm.get("cache_remaining_seconds",0)>0
    if not checks["fresh_warm"]:
        raise RuntimeError("q23_no_cacheable_warm")
    # Two simultaneous callers, within the original nginx burst and
    # connection limits. This is not a claim of parallel backend execution.
    time.sleep(10.4)
    barrier=threading.Barrier(2,timeout=5)
    def hit(_):
        barrier.wait()
        return call("model",row,paced=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(hit,range(2)))
    last=time.monotonic()
    hits=[r for r,_ in results]
    times["hot_hits"]=[ms for _,ms in results]
    checks["both_tls_cache_hits"]=all(r.get("cache_hit") is True and r.get("status")==warm["status"] and r.get("evidence")==warm["evidence"] and r.get("retrieved_at")==warm["retrieved_at"] for r in hits)
    checks["hot_quota_unchanged"]=all(r.get("budget")==warm.get("budget") for r in hits)
    checks["hot_ttl_bounded"]=all(0<r.get("cache_remaining_seconds",0)<=warm["cache_remaining_seconds"] for r in hits)
    other,times["other_chat"]=call("model",row|{"chat":"fixture_other"})
    checks["cross_chat_cold"]=other.get("status")=="ok" and other.get("cache_hit") is False and other.get("retrieved_at")!=warm["retrieved_at"] and other.get("evidence")==warm["evidence"]
    refreshed,times["refresh"]=call("model",row|{"request":request|{"refresh":True}})
    checks["refresh_cold"]=refreshed.get("status")=="ok" and refreshed.get("cache_hit") is False and refreshed.get("retrieved_at")!=warm["retrieved_at"]
    checks["refresh_charged"]=refreshed.get("budget",{}).get("remaining")==other.get("budget",{}).get("remaining",0)-1
    add={"action":"attachment_add","user":user,"chat":chat,
         "request":{"profile":"standard","mime":"application/pdf",
                    "data_b64":base64.b64encode(pdf_fixture()).decode("ascii")}}
    attachment,_=call("consent",add)
    aid=attachment.get("attachment_id")
    if attachment.get("status")!="ok" or not isinstance(aid,str):
        raise RuntimeError("q23_attachment_add")
    pdf=row|{"request":{"operation":"pdf","profile":"standard","attachment_id":aid}}
    before,_=call("model",pdf)
    checks["attachment_before_restart"]=before.get("status")=="ok" and before.get("page_count")==1
    # Only the disposable gateway service is stopped. Its actual systemd
    # socket remains enabled and must reactivate it on the next TLS call.
    gateway="tethys-c008-gateway.service"
    old_invocation=remote.prop(gateway,"InvocationID")
    remote.system("stop",gateway)
    checks["socket_retained"]=remote.prop("tethys-c008-gateway.socket","ActiveState")=="active"
    checks["gateway_stopped"]=remote.prop(gateway,"ActiveState")=="inactive"
    after,times["after_restart"]=call("model",row)
    checks["reactivated"]=remote.prop(gateway,"ActiveState")=="active" and bool(old_invocation) and remote.prop(gateway,"InvocationID")!=old_invocation
    checks["cache_not_persisted"]=after.get("status")=="ok" and after.get("cache_hit") is False and after.get("retrieved_at")!=refreshed.get("retrieved_at") and after.get("evidence")==warm["evidence"]
    checks["quota_reset"]=after.get("budget",{}).get("remaining")==warm.get("budget",{}).get("remaining")
    denied,_=call("model",pdf)
    checks["attachment_not_persisted"]=denied.get("status")=="invalid_request" and denied.get("error")=="attachment_unavailable"
    print(json.dumps({"status":"passed" if all(checks.values()) else "failed",
                      "checks":checks,"elapsed_ms":times,
                      "scope":"real TLS, systemd socket reactivation, fake operator; no live provider"}),flush=True)
    if not all(checks.values()):
        raise RuntimeError("q23_cache_lifecycle")


def exercise():
    if os.geteuid()!=0 or os.environ.get("GITHUB_ACTIONS")!="true":
        raise RuntimeError("disposable CI runner only")
    for p in (remote.ROOT,remote.AUTH,remote.RUN,remote.STATE,
              Path("/run/tethys-search-ingress"),Path("/var/lib/tethys-search/ingress"),
              remote.UNIT_DIR/remote.SERVICE):
        if os.path.lexists(p):
            raise RuntimeError("remote fixture path collision")
    if run("ss","-H","-ltn","sport","=",":18443").strip() or run("ss","-H","-ltn","sport","=",":18444").strip():
        raise RuntimeError("remote fixture port collision")
    os.umask(0o022)
    remote.ROOT.mkdir(mode=0o755)
    shutil.copytree(SOURCE/"src",remote.ROOT/"src",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    shutil.copytree(SOURCE/"deploy/c008-remote",remote.ROOT/"deploy/c008-remote")
    (remote.ROOT/"scripts").mkdir()
    remote.STATE.mkdir(parents=True,mode=0o700)
    auth_runtime=Path("/run/tethys-search-ingress")
    auth_runtime.mkdir(mode=0o755)
    data=Path("/var/lib/tethys-search/ingress")
    data.mkdir(parents=True)
    www=pwd.getpwnam("www-data")
    for name in ("body","proxy"):
        p=data/name
        p.mkdir(mode=0o700)
        os.chown(p,www.pw_uid,www.pw_gid)
    run("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=C008 CI",
        "-addext","subjectAltName=IP:"+IP,"-keyout",str(remote.STATE/"server.key"),
        "-out",str(remote.STATE/"server.pem"))
    shutil.copyfile(remote.STATE/"server.pem",remote.STATE/"ca.pem")
    for role,username in (("family","family1"),("ai","yuki")):
        path=auth_runtime/(role+".htpasswd")
        path.write_bytes(run("htpasswd","-n","-i","-B","-C","5",username,data=b"ci-fixture-only\n"))
        os.chown(path,0,www.pw_gid)
        path.chmod(0o640)
    expected=c003_config.nginx_config(*VALUES).encode()
    import sys
    sys.path.insert(0,str(SOURCE/"src"))
    from tethys_remote.ingress import extend_config
    candidate=extend_config(expected.decode(),expected.decode(),IP).encode()
    remote.NGINX.write_bytes(expected)
    remote.NGINX.chmod(0o600)
    unit=remote.UNIT_DIR/remote.SERVICE
    unit.write_text("[Unit]\nDescription=Disposable C003 fixture\n[Service]\nType=simple\nExecStart=/usr/sbin/nginx -c "+str(remote.NGINX)+" -g 'daemon off;'\n")
    run("ip","address","add",IP+"/32","dev","lo")
    try:
        remote.system("daemon-reload")
        remote.system("start",remote.SERVICE)
        import socket
        for _ in range(40):
            try:
                with socket.create_connection((IP,18444),timeout=.2,source_address=("127.0.0.1",0)):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("fixture nginx not ready")
        revision="a"*40
        old_command=remote.command
        def command(*args,**kwargs):
            if args==("/usr/bin/python3","-B",str(remote.ROOT/"scripts/c006_c007_remote_inspect.py")):
                return json.dumps({"status":"remote_preflight_ready","baseline_sha256":remote.sha(expected),
                                   "candidate_sha256":remote.sha(candidate)}).encode()
            return old_command(*args,**kwargs)
        with patch.object(remote,"BASELINE_SHA",remote.sha(expected)),patch.object(remote,"CANDIDATE_SHA",remote.sha(candidate)),patch.object(remote,"command",side_effect=command),patch.object(remote,"c005",return_value=True),patch.object(remote,"firewall_snapshot",return_value=b"fixture"):
            try:
                result=remote.apply(revision,VALUES,expected,candidate)
            except remote.AcceptanceError as exc:
                print(json.dumps({"checks":exc.checks,"probes":exc.probes},sort_keys=True),flush=True)
                raise
            assert result["status"]=="remote_ingress_local_ready_ai_host_pending"
            assert all(result["checks"].values())
            m=remote.load_install(revision,expected,candidate)
            assert all(remote.prop(name,"UnitFileState")=="enabled" for name in remote.SOCKETS)
            exercise_cache_lifecycle()
            remote.restore(expected,candidate,m["mode"],m["gid"],VALUES)
            remote.stop_bridges()
            for name in remote.UNITS:
                (remote.UNIT_DIR/name).unlink()
            remote.system("daemon-reload")
            assert remote.NGINX.read_bytes()==expected
            assert not (remote.RUN/"model.sock").exists() and not (remote.RUN/"consent.sock").exists()
            print(json.dumps({"status":"passed","checks":result["checks"],"probes":result["probes"],
                              "rollback":True,"scope":"real TLS nginx, systemd bridges and gateway, fake operator/C005/firewall preflight"}),flush=True)
    finally:
        sp.run(["systemctl","stop",*remote.SOCKETS,*remote.SERVICES,remote.SERVICE],capture_output=True,timeout=45)
        run("ip","address","del",IP+"/32","dev","lo")
        unit.unlink(missing_ok=True)
        remote.system("daemon-reload")

if __name__=="__main__":
    # Run inside the existing local install lifecycle before it tears down.
    local_fixture.main(before_rollback=exercise)

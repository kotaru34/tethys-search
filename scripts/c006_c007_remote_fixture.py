#!/usr/bin/env python3
"""CI-only actual TLS nginx + Unix bridge with mock application backend."""
import json
import os
from pathlib import Path
import pwd
import secrets
import signal
import socket
import ssl
import subprocess as sp
import sys
import tempfile
import time
import http.client
import base64
import shutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import c003_config
from tethys_remote.ingress import extend_config,family_visual_config,FAMILY_ROOT,AUTH_DIR,RUN
from tethys_remote.http_bridge import handle
from tethys_remote.client import RemoteClient
from unittest.mock import patch
from types import SimpleNamespace

IP="10.231.254.10"
SOURCE="10.231.254.12"
EDGE="10.231.254.11"
PORTS=(18443,18444)
ROW={"action":"execute","user":"fixture_user","chat":"fixture_chat","request":{"operation":"search","profile":"standard","query":"FreeBSD"}}

def run(*args,data=None):
    return sp.check_output(args,input=data,stderr=sp.PIPE,timeout=45)

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def mock_backend(role,row):
    return {"status":"ok","fixture_role":role,"fixture_action":row["action"],"fixture_user":row["user"]}

def server(path,role,nginx_uid,gid):
    listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    listener.bind(str(path))
    os.chown(path,0,gid)
    os.chmod(path,0o660)
    listener.listen(2)
    pid=os.fork()
    if pid==0:
        try:
            while True:
                conn,_=listener.accept()
                with conn:
                    handle(conn,role,nginx_uid,lambda row:mock_backend(role,row))
        finally:
            os._exit(0)
    listener.close()
    return pid

def main():
    require(os.geteuid()==0 and os.environ.get("GITHUB_ACTIONS")=="true","disposable_ci_only")
    require(not run("ss","-H","-ltn","sport","=",":18443").strip() and not run("ss","-H","-ltn","sport","=",":18444").strip(),"fixture_port_collision")
    run("ip","address","add",IP+"/32","dev","lo")
    pids=[]
    nginx=None
    try:
        with tempfile.TemporaryDirectory(prefix="c008-remote-fixture-",dir="/run") as tmp:
            d=Path(tmp)
            d.chmod(0o755)
            worker=pwd.getpwnam("www-data")
            os.chown(d,0,worker.pw_gid)
            for name in ("body","proxy"):
                p=d/name
                p.mkdir(mode=0o700)
                os.chown(p,worker.pw_uid,worker.pw_gid)
            run("openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                "-subj","/CN=C008 CI fixture","-addext","subjectAltName=IP:"+IP,
                "-keyout",str(d/"server.key"),"-out",str(d/"server.pem"))
            passwords={name:secrets.token_urlsafe(32) for name in ("family","ai","model","consent")}
            for role,user in (("family","family1"),("ai","yuki"),("model","c008-model"),("consent","c008-consent")):
                p=d/(role+".htpasswd")
                p.write_bytes(run("htpasswd","-n","-i","-B","-C","5",user,data=(passwords[role]+"\n").encode()))
                os.chown(p,0,worker.pw_gid)
                p.chmod(0o640)
            base=c003_config.nginx_config(IP,EDGE,"family.example.org",SOURCE)
            candidate=extend_config(base,base,IP)
            candidate=family_visual_config(candidate,candidate,"family.example.org")
            shutil.copytree(ROOT/"deploy/family-visual",d/"family-visual")
            (d/"family-visual").chmod(0o755)
            for asset in (d/"family-visual").iterdir():
                asset.chmod(0o644)
            candidate=candidate.replace(FAMILY_ROOT,str(d/"family-visual"))
            # Replace only fixed fixture filesystem prefixes, not route policy.
            for path in (c003_config.STATE,c003_config.AUTH_RUNTIME,"/var/lib/tethys-search/ingress",AUTH_DIR,RUN):
                candidate=candidate.replace(path,str(d))
            conf=d/"nginx.conf"
            conf.write_text(candidate)
            for role in ("model","consent"):
                pids.append(server(d/(role+".sock"),role,worker.pw_uid,worker.pw_gid))
            run("/usr/sbin/nginx","-t","-c",str(conf))
            nginx=sp.Popen(["/usr/sbin/nginx","-c",str(conf),"-g","daemon off;"],stdout=sp.DEVNULL,stderr=sp.DEVNULL)
            # Connect via the pre-existing loopback ACL exception; bind source
            # 127.0.0.1 explicitly for all test HTTPS calls.
            ctx=ssl.create_default_context(cafile=str(d/"server.pem"))
            for _ in range(40):
                try:
                    with socket.create_connection((IP,18444),timeout=.2,source_address=("127.0.0.1",0)):
                        break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("nginx_fixture_not_ready")
            last_call=[0.0]
            def paced():
                # Keep the actual C003 12/min rate budget, including rejected
                # credentials. The fixture never relaxes production limits.
                delay=5.1-(time.monotonic()-last_call[0])
                if delay>0:
                    time.sleep(delay)
                last_call[0]=time.monotonic()
            def call(path,role,row=ROW,method="POST"):
                paced()
                username={"family":"family1","ai":"yuki","model":"c008-model","consent":"c008-consent"}[role]
                auth=base64.b64encode((username+":"+passwords[role]).encode()).decode()
                conn=http.client.HTTPSConnection(IP,18444,timeout=10,context=ctx,source_address=("127.0.0.1",0))
                try:
                    conn.request(method,path,body=json.dumps(row).encode(),headers={"Authorization":"Basic "+auth,"Content-Type":"application/json"})
                    r=conn.getresponse()
                    return r.status,r.read(262144)
                finally:
                    conn.close()
            def family_call(path,*,row=None,origin="https://family.example.org",role="family",extra=None):
                user={"family":"family1","model":"c008-model"}[role]
                auth=base64.b64encode((user+":"+passwords[role]).encode()).decode()
                headers={"Host":"family.example.org","Authorization":"Basic "+auth}
                if origin is not None:
                    headers["Origin"]=origin
                if row is not None:
                    headers["Content-Type"]="application/json"
                headers.update(extra or {})
                conn=http.client.HTTPSConnection(IP,18443,timeout=10,context=ctx,source_address=("127.0.0.1",0))
                try:
                    conn.request("GET" if row is None else "POST",path,body=json.dumps(row).encode() if row is not None else None,headers=headers)
                    r=conn.getresponse()
                    return r.status,r.read(262144),r.getheader("Content-Security-Policy",""),r.getheader("Cache-Control","")
                finally:
                    conn.close()
            checks={}
            code,body,csp,cache=family_call("/reverse-image")
            checks["family_visual_page"]=code==200 and b"Reverse image search" in body and "img-src 'none'" in csp and cache=="no-store"
            checks["family_visual_assets"]=all(family_call(p)[0]==200 for p in ("/reverse-image.js","/reverse-image.css"))
            checks["native_proxy_paths_denied"]=all(family_call(p)[0]==404 for p in ("/image","/image?url=fixture&h=fixture","/image_proxy","/favicon_proxy","/stats/errors","/metrics"))
            visual={"action":"url_grant","session":"a"*32,"request":{"profile":"standard","mode":"visual_similarity","providers":["yandex_cbir"],"url":"https://example.org/image.jpg"}}
            checks["family_cross_origin_denied"]=family_call("/reverse-image/consent",row=visual,origin="https://evil.example.org")[0]==403
            checks["family_missing_origin_denied"]=family_call("/reverse-image/consent",row=visual,origin=None)[0]==403
            checks["family_model_credential_denied"]=family_call("/reverse-image/consent",row=visual,role="model")[0]==401
            code,body,_,_=family_call("/reverse-image/consent",row=visual,extra={"X-Tethys-Family-User":"forged"})
            from tethys_remote.family_visual import family_request,FAMILY_HEADER
            expected=family_request("consent",{FAMILY_HEADER:b"family1"},visual)["user"]
            checks["family_identity_from_nginx"]=code==200 and json.loads(body)["fixture_user"]==expected
            denied=visual|{"action":"execute","request":{"profile":"standard","operation":"search","query":"fixture"}}
            checks["family_general_api_denied"]=family_call("/reverse-image/search",row=denied)[0]==403
            search=visual|{"action":"execute","request":visual["request"]|{"operation":"reverse_image","consent_id":"grant_fixture"}}
            code,body,_,_=family_call("/reverse-image/search",row=search)
            checks["family_visual_route"]=code==200 and json.loads(body)["fixture_role"]=="model" and json.loads(body)["fixture_user"]==expected
            # Test denials before successes: nginx's per-account and global
            # request budgets are deliberately retained in the fixture.
            checks["model_not_consent"]=call("/v1/consent","model")[0]==401
            checks["consent_not_model"]=call("/v1/tool","consent")[0]==401
            checks["legacy_ai_not_model"]=call("/v1/tool","ai")[0]==401
            checks["family_not_model"]=call("/v1/tool","family")[0]==401
            checks["method_denied"]=call("/v1/tool","model",method="GET")[0]==405
            checks["query_denied"]=call("/v1/tool?x=1","model")[0]==400
            code,body=call("/v1/tool","model")
            checks["model_roundtrip"]=code==200 and json.loads(body)["fixture_role"]=="model"
            code,body=call("/v1/consent","consent",ROW|{"action":"attachment_remove"})
            checks["consent_roundtrip"]=code==200 and json.loads(body)["fixture_role"]=="consent"
            code,body=call("/v1/tool","model",ROW|{"action":"attachment_grant"})
            checks["model_action_denied"]=code==403
            paced()
            original=http.client.HTTPSConnection
            def fixture_connection(*args,**kwargs):
                return original(*args,**kwargs,source_address=("127.0.0.1",0))
            # Do not replace stdlib HTTPSConnection itself: CPython's
            # constructor references that class in super(HTTPSConnection,...).
            fixture_http=SimpleNamespace(client=SimpleNamespace(HTTPSConnection=fixture_connection,
                                              HTTPException=http.client.HTTPException))
            with patch("tethys_remote.client.http",fixture_http):
                client=RemoteClient(IP,d/"server.pem","model",passwords["model"])
                result=client.search_web("fixture_user","fixture_chat",ROW["request"])
            checks["real_tls_client"]=result.get("fixture_role")=="model" and result.get("status")=="ok"
            checks["no_temp_body_files"]=not any((d/"body").iterdir()) and not any((d/"proxy").iterdir())
            require(all(checks.values()),"remote_fixture_failed_"+str(checks))
            print(json.dumps({"status":"passed","checks":checks,"scope":"real TLS nginx, actual worker Unix peer, mock gateway"}),flush=True)
    finally:
        if nginx is not None:
            nginx.terminate()
            try:
                nginx.wait(timeout=10)
            except sp.TimeoutExpired:
                nginx.kill()
                nginx.wait()
        for pid in pids:
            try:
                os.kill(pid,signal.SIGTERM)
                os.waitpid(pid,0)
            except (ProcessLookupError,ChildProcessError):
                pass
        run("ip","address","del",IP+"/32","dev","lo")

if __name__=="__main__":
    main()

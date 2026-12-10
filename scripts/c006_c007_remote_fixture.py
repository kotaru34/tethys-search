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
import concurrent.futures
import hashlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
import c003_config
from tethys_remote.ingress import extend_config,AUTH_DIR,RUN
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

def temp_body_absent(directory):
    # Check live directory contents as well as deleted-but-open files
    # held by nginx workers. Only fixture paths are inspected.
    roots=tuple(str(directory/name)+"/" for name in ("body","proxy"))
    if any(any((directory/name).iterdir()) for name in ("body","proxy")):
        return False
    for proc in Path("/proc").iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            if (proc/"comm").read_text().strip()!="nginx":
                continue
            for fd in (proc/"fd").iterdir():
                try:
                    if os.readlink(fd).startswith(roots):
                        return False
                except FileNotFoundError:
                    pass
        except (FileNotFoundError,ProcessLookupError):
            pass
    return True

def mock_backend(role,row,directory):
    out={"status":"ok","fixture_role":role,"fixture_action":row["action"]}
    if row["chat"]=="fixture_large":
        data=base64.b64decode(row["request"]["data_b64"],validate=True)
        out.update(decoded_bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),
                   no_live_temp_body=temp_body_absent(directory))
    if row["chat"]=="fixture_hold":
        (directory/("hold-"+role)).touch()
        deadline=time.monotonic()+8
        while not (directory/"release").exists():
            if time.monotonic()>=deadline:
                raise RuntimeError("fixture_hold_timeout")
            time.sleep(.025)
    return out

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
                    handle(conn,role,nginx_uid,lambda row:mock_backend(role,row,path.parent))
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
            def call(path,role,row=ROW,method="POST",*,pace=True):
                if pace:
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
            checks={}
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
            # Maximum supported raw attachment through the real TLS/Unix
            # path. Synthetic bytes only; the gateway is deliberately mocked.
            raw=b"\x00"*(8*1024*1024)
            large=ROW|{"action":"attachment_add","chat":"fixture_large",
                       "request":{"profile":"standard","mime":"application/pdf",
                                  "data_b64":base64.b64encode(raw).decode("ascii")}}
            code,body=call("/v1/consent","consent",large)
            result=json.loads(body) if code==200 else {}
            checks["max_attachment_transport"]=code==200 and result.get("decoded_bytes")==len(raw) and result.get("sha256")==hashlib.sha256(raw).hexdigest()
            checks["no_live_temp_body"]=result.get("no_live_temp_body") is True
            # Verify the independent model route does not inherit 12 MiB.
            oversized=ROW|{"request":{"operation":"search","query":"x"*65536}}
            checks["model_oversize_denied"]=call("/v1/tool","model",oversized)[0]==413
            # Drain the unchanged 12/min burst before two simultaneous
            # legitimate calls. Keep the two admitted requests in flight
            # at their respective mock bridge backends.
            time.sleep(16)
            hold=ROW|{"chat":"fixture_hold"}
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                model=pool.submit(call,"/v1/tool","model",hold,pace=False)
                consent=pool.submit(call,"/v1/consent","consent",hold|{"action":"attachment_remove"},pace=False)
                try:
                    until=time.monotonic()+5
                    while not all((d/("hold-"+role)).exists() for role in ("model","consent")) and time.monotonic()<until:
                        time.sleep(.025)
                    checks["two_simultaneous_admitted"]=all((d/("hold-"+role)).exists() for role in ("model","consent"))
                    checks["third_while_busy_rate_or_conn_denied"]=call("/v1/tool","model",pace=False)[0]==429
                finally:
                    (d/"release").touch()
                checks["admitted_calls_complete"]=model.result()[0]==200 and consent.result()[0]==200
            # Separate fast sequential burst; observe actual rate rejection
            # without changing nginx configuration or sending more than five.
            time.sleep(16)
            burst=[call("/v1/tool","model",pace=False)[0] for _ in range(5)]
            checks["bounded_rate_burst"]=200 in burst and 429 in burst and set(burst)<={200,429}
            checks["no_temp_body_files"]=temp_body_absent(d)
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

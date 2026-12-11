#!/usr/bin/env python3
"""CI-only remote activation using the already running local fake-operator fixture.
Actual systemd, nginx, TLS, users and Unix sockets. Only production preflight,
C005 and firewall inventory are explicitly substituted, not the transaction.
"""
import json
import base64
import http.client
import ssl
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

def product_family_roundtrip(candidate,manifest,data):
    """Actual role-separated systemd gateway + TLS reload, synthetic backend."""
    from tethys_remote.ingress import family_visual_config
    family=VALUES[2]
    product=family_visual_config(candidate.decode(),candidate.decode(),family).encode()
    assets=remote.ROOT/"deploy/family-visual"
    shutil.copytree(SOURCE/"deploy/family-visual",assets)
    before_pid=remote.prop(remote.SERVICE,"MainPID")
    remote.atomic(remote.NGINX,product,manifest["mode"],manifest["gid"])
    ctx=ssl.create_default_context(cafile=str(remote.STATE/"ca.pem"))
    checks={}
    last=[0.0]
    def call(path,action=None,request=None,*,user="family1",session="a"*32,origin=None,extra=None):
        delay=1.05-(time.monotonic()-last[0])
        if delay>0:
            time.sleep(delay)
        last[0]=time.monotonic()
        headers={"Host":family,"Authorization":"Basic "+base64.b64encode((user+":ci-fixture-only").encode()).decode(),"Connection":"close"}
        body=None
        if action is not None:
            headers.update({"Content-Type":"application/json","Origin":origin if origin is not None else "https://"+family})
            body=json.dumps({"action":action,"session":session,"request":request},separators=(",",":")).encode()
        headers.update(extra or {})
        conn=http.client.HTTPSConnection(IP,18443,timeout=25,context=ctx,source_address=("127.0.0.1",0))
        try:
            conn.request("GET" if action is None else "POST",path,body=body,headers=headers)
            res=conn.getresponse()
            raw=res.read(262145)
            assert len(raw)<=262144
            return res.status,raw,res.getheader("Content-Security-Policy","")
        finally:
            conn.close()
    def request(action,row,**kw):
        path="/reverse-image/search" if action=="execute" else "/reverse-image/consent"
        code,raw,_=call(path,action,row,**kw)
        assert code==200, "family_fixture_http_"+str(code)
        return json.loads(raw)
    try:
        remote.reload_nginx()
        for _ in range(10):
            code,raw,csp=call("/reverse-image")
            if code==200 and b"Reverse image search" in raw and "img-src 'none'" in csp:
                break
        else:
            raise RuntimeError("family_product_reload")
        checks["family_authenticated_page"]=True
        checks["family_assets"]=all(call(path)[0]==200 for path in ("/reverse-image.js","/reverse-image.css"))
        checks["family_native_proxy_denial"]=call("/image?url=fixture&h=fixture")[0]==404
        visual={"profile":"standard","mode":"visual_similarity","providers":["yandex_cbir"]}
        url=visual|{"url":"https://example.org/public-fixture.jpg","crop":[0,0,800,900]}
        grant=request("url_grant",url)
        assert grant["status"]=="ok"
        payload=url|{"operation":"reverse_image","consent_id":grant["consent_id"]}
        checks["url_cross_user_denied"]=request("execute",payload,user="family2")["status"]=="invalid_request"
        checks["url_cross_chat_denied"]=request("execute",payload,session="b"*32)["status"]=="invalid_request"
        checks["url_wrong_crop_denied"]=request("execute",payload|{"crop":[0,0,700,900]})["status"]=="invalid_request"
        out=request("execute",payload)
        checks["url_real_gateway_roundtrip"]=out["status"]=="ok" and out.get("result_kind")=="visual_references" and bool(out.get("matches")) and out.get("identity_verified") is False
        checks["url_single_use"]=request("execute",payload)["status"]=="invalid_request"
        # Maximum allowed binary attachment, synthetic bytes only. No
        # image decoding/provider use is requested. Ownership and cleanup
        # cross the real TLS, bridge and gateway boundaries.
        from tethys_evidence.attachments import MAX_INPUT
        upload={"profile":"standard","mime":"image/png","data_b64":base64.b64encode(bytes(MAX_INPUT)).decode()}
        added=request("attachment_add",upload,session="c"*32)
        assert added["status"]=="ok"
        remove={"profile":"standard","attachment_id":added["attachment_id"]}
        checks["max_attachment_transport"]=True
        checks["attachment_cross_user_denied"]=request("attachment_remove",remove,user="family2",session="c"*32)["status"]=="invalid_request"
        checks["attachment_removed"]=request("attachment_remove",remove,session="c"*32)["status"]=="ok"
        checks["attachment_replay_denied"]=request("attachment_remove",remove,session="c"*32)["status"]=="invalid_request"
        checks["no_temp_body_files"]=not any((data/"body").iterdir()) and not any((data/"proxy").iterdir())
        checks["nginx_master_preserved"]=remote.prop(remote.SERVICE,"MainPID")==before_pid
        checks["bridge_isolation_preserved"]=remote.services_ok()
        assert all(checks.values()),str(checks)
        print(json.dumps({"product_family_checks":checks,"scope":"real TLS nginx, systemd role bridges and gateway, synthetic operator; no provider traffic"},sort_keys=True),flush=True)
    finally:
        remote.atomic(remote.NGINX,candidate,manifest["mode"],manifest["gid"])
        remote.reload_nginx()
        assert remote.NGINX.read_bytes()==candidate
        for _ in range(10):
            code,_,csp=call("/reverse-image")
            if code!=200 and "img-src 'none'" not in csp:
                break
        else:
            raise RuntimeError("family_product_rollback_unconfirmed")
    return checks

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
        content=run("htpasswd","-n","-i","-B","-C","5",username,data=b"ci-fixture-only\n")
        if role=="family":
            content+=run("htpasswd","-n","-i","-B","-C","5","family2",data=b"ci-fixture-only\n")
        path.write_bytes(content)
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
            product_checks=product_family_roundtrip(candidate,m,data)
            assert all(product_checks.values())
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

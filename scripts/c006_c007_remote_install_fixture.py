#!/usr/bin/env python3
"""CI-only remote activation using the already running local fake-operator fixture.
Actual systemd, nginx, TLS, users and Unix sockets. Only production preflight,
C005 and firewall inventory are explicitly substituted, not the transaction.
"""
import json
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

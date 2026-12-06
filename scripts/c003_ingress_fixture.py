#!/usr/bin/env python3
"""Offline integration of the rendered nginx config with a local mock core."""
import base64
import grp
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time

import c003_config as cfg

FAMILY, API = "family.example.test", "192.168.254.2"
EDGE, AI = "192.168.254.3", "192.168.254.4"
PASSWORDS = {"family1":"fixture-one","family2":"fixture-two","yuki":"fixture-ai"}

def require(ok, label):
    if not ok:
        raise AssertionError(label)

def run(args, data=None):
    return subprocess.run(args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True).stdout

def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]

class Core(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass
    def do_GET(self):
        if self.path.startswith("/search?"):
            content = json.dumps({"auth_forwarded":bool(self.headers.get("Authorization")),
                                  "cookie_forwarded":bool(self.headers.get("Cookie")),
                                  "host":self.headers.get("Host")}).encode()
            kind = "application/json"
        else:
            content,kind = b"Tethys Search fixture","text/html"
        self.send_response(200)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Set-Cookie","fixture=1; Path=/")
        self.end_headers()
        self.wfile.write(content)

def main():
    require(os.geteuid()==0,"fixture requires isolated root CI runner")
    nginx=shutil.which("nginx")
    require(nginx and shutil.which("htpasswd"),"nginx and htpasswd required")
    core=ThreadingHTTPServer(("127.0.0.1",0),Core)
    thread=threading.Thread(target=core.serve_forever,daemon=True)
    thread.start()
    p=None
    aliases=[]
    try:
        for address in (API, EDGE, AI):
            run(["ip","addr","add",address+"/32","dev","lo"])
            aliases.append(address)
        with tempfile.TemporaryDirectory(prefix="c003-fixture-") as directory:
            d=Path(directory)
            d.chmod(0o755)
            private = d/"private"
            private.mkdir(mode=0o700)
            runtime = d/"runtime"
            runtime.mkdir(mode=0o755)
            for role,names in (("family",("family1","family2")),("ai",("yuki",))):
                lines=[run(["htpasswd","-n","-i","-B","-C","10",name],
                           (PASSWORDS[name]+"\n").encode()).strip() for name in names]
                (private/(role+".htpasswd")).write_bytes(b"\n".join(lines)+b"\n")
                (private/(role+".htpasswd")).chmod(0o640)
                original = private/(role+".htpasswd")
                os.chown(original,0,grp.getgrnam("www-data").gr_gid)
                require(subprocess.run(["runuser","-u","www-data","--","test","-r",str(original)]).returncode!=0,"private auth unexpectedly readable")
                run(["install","-o","root","-g","www-data","-m","0640",str(original),str(runtime/original.name)])
                run(["runuser","-u","www-data","--","test","-r",str(runtime/original.name)])
            run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                 "-subj","/CN=fixture","-addext","subjectAltName=IP:127.0.0.1,IP:"+API+"",
                 "-keyout",str(d/"server.key"),"-out",str(d/"server.pem")])
            ports=(free_port(),free_port())
            require(ports[0]!=ports[1],"duplicate fixture port")
            text=cfg.nginx_config(API,EDGE,FAMILY,AI)
            text=text.replace(cfg.STATE,str(d)).replace("/run/tethys-search-ingress/nginx.pid",str(d/"nginx.pid"))
            text=text.replace(cfg.AUTH_RUNTIME,str(runtime))
            text=text.replace("/var/lib/tethys-search/ingress/",str(d)+"/")
            text=text.replace("127.0.0.1:8080","127.0.0.1:"+str(core.server_port))
            for old,new in zip(cfg.PORTS,ports):
                text=text.replace("listen "+API+":"+str(old)+" ssl;","listen "+API+":"+str(new)+" ssl;")
                text=text.replace("127.0.0.1:"+str(old),"127.0.0.1:"+str(new))
            conf=d/"nginx.conf"
            conf.write_text(text)
            run([nginx,"-t","-c",str(conf)])
            p=subprocess.Popen([nginx,"-c",str(conf),"-g","daemon off;"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            ctx=ssl.create_default_context(cafile=str(d/"server.pem"))
            def get(role,path="/",user=None,source="127.0.0.1",cookie=False,destination="127.0.0.1"):
                host=FAMILY if role==0 else API
                c=http.client.HTTPSConnection(destination,ports[role],context=ctx,timeout=8,source_address=(source,0))
                headers={"Host":host}
                if user:
                    headers["Authorization"]="Basic "+base64.b64encode((user+":"+PASSWORDS[user]).encode()).decode()
                if cookie:
                    headers["Cookie"]="fixture=1"
                try:
                    c.request("GET",path,headers=headers)
                    r=c.getresponse()
                    return r.status,r.read(),r.getheader("Set-Cookie")
                finally:
                    c.close()
            for _ in range(40):
                try:
                    get(0)
                    break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("nginx fixture readiness failed")
            require(get(0)[0]==401,"anonymous family")
            require(get(0,user="family1")[0]==200,"family1")
            require(get(0,user="family2")[0]==200,"family2")
            require(get(0,user="yuki")[0]==401,"cross-role family")
            require(get(0,user="family1",source="127.0.0.2")[0]==403,"non-Caddy source ACL")
            require(get(0,"/image_proxy",user="family1")[0]==404,"image proxy")
            require(get(0,user="family1",source=EDGE,destination=API)[0]==200,"Caddy direct family source")
            require(get(0,user="family1",source=AI,destination=API)[0]==403,"AI source denied family port")
            require(get(1,"/preferences",user="yuki")[0]==404,"AI path isolation")
            path="/search?format=json&q=fixture"
            require(get(1,path)[0]==401,"anonymous AI")
            require(get(1,path,user="family1")[0]==401,"cross-role AI")
            require(get(1,path,user="yuki",source=EDGE,destination=API)[0]==403,"Caddy denied direct AI port")
            time.sleep(6)
            status,body,cookie=get(1,path,user="yuki",cookie=True,source=AI,destination=API)
            data=json.loads(body)
            require(status==200 and data=={"auth_forwarded":False,"cookie_forwarded":False,"host":API}
                    and cookie is None,"AI forwarding and credentials")
            statuses=[get(1,path)[0] for _ in range(6)]
            require(429 in statuses and set(statuses)<={401,429},"AI rate limit")
            print(json.dumps({"status":"passed","nginx_config_test":True,"tls":True,
                              "role_auth":True,"source_acl":True,"credentials_stripped":True,
                              "ai_rate_limit":True,"direct_ip_tls":True,"cross_source_denied":True,"private_parent_preserved":True,"runtime_auth_readable":True,"mock_core_only":True},sort_keys=True))
    finally:
        if p is not None:
            p.terminate()
            p.wait(timeout=10)
        for address in reversed(aliases):
            run(["ip","addr","del",address+"/32","dev","lo"])
        core.shutdown()
        core.server_close()

if __name__=="__main__":
    main()

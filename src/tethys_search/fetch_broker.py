"""Per-job Unix RPC. Fixed profile, no listen on TCP, bounded single-threaded broker."""
import base64
import ipaddress
import json
import os
from pathlib import Path
import socket
import socketserver
import sys
import time

from .fetch_policy import FetchError,PROFILES,target
from .fetch_filters import validate_allow,DOMAINS
from .fetch_snapshot import load_snapshot
from .fetch_transport import Transport,MAX_BODY
from tethys_quality.pool_cache import pool_for

MAX_FRAME=3*1024*1024
RESOURCE_TYPES=frozenset(("document","stylesheet","script","xhr","fetch","other","image",
                          "media","font","websocket","eventsource","manifest","ping"))

def encode(obj):
    return json.dumps(obj,ensure_ascii=True,separators=(",",":")).encode()+b"\n"

def read_frame(f,limit=MAX_FRAME):
    raw=f.readline(limit+1)
    if not raw or len(raw)>limit or not raw.endswith(b"\n"):
        raise FetchError("invalid_frame")
    obj=json.loads(raw)
    if not isinstance(obj,dict):
        raise FetchError("invalid_frame")
    return obj

def request(path,url,resource="document",method="GET",follow=True):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.settimeout(35)
        s.connect(str(path))
        s.sendall(encode({"url":url,"resource":resource,"method":method,"follow":follow}))
        with s.makefile("rb") as f:
            result=read_frame(f)
    if result.get("status")!="ok":
        raise FetchError(result.get("error","broker_failed"))
    result["body"]=base64.b64decode(result["body"],validate=True)
    return result

def config_load(path):
    row=json.loads(Path(path).read_text())
    if set(row)!={"profile","dns","extra","tor_proxy","adblock","allow"} or row["profile"] not in PROFILES:
        raise FetchError("invalid_broker_config")
    if type(row["adblock"]) is not bool:
        raise FetchError("invalid_broker_config")
    row["extra"]=tuple(ipaddress.IPv4Network(x) for x in row["extra"])
    row["allow"]=validate_allow(row["allow"])
    if row["profile"]=="tor":
        host,port=row["tor_proxy"]
        if not ipaddress.IPv4Address(host).is_private or type(port) is not int or not 1<=port<=65535:
            raise FetchError("invalid_tor_proxy")
        row["tor_proxy"]=(host,port)
    elif row["tor_proxy"] is not None:
        raise FetchError("invalid_broker_config")
    return row

class Broker(socketserver.UnixStreamServer):
    def __init__(self,path,transport,allow=(),adblock=True):
        self.transport=transport
        self.allow=allow
        self.adblock=adblock
        super().__init__(str(path),Handler)
    def handle_error(self,request,client_address):
        # Never log untrusted request contents or response bodies.
        pass

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(5)
        try:
            row=read_frame(self.rfile,16384)
            if set(row)!={"url","resource","method","follow"} or row["resource"] not in RESOURCE_TYPES or type(row["follow"]) is not bool:
                raise FetchError("invalid_request")
            # Only top-level documents may follow redirects. Resource redirects
            # never alias a response into a different browser origin.
            if row["follow"] and row["resource"]!="document":
                raise FetchError("invalid_request")
            rep=self.server.transport.get(row["url"],method=row["method"],resource=row["resource"],
                follow=row["follow"],allow=self.server.allow,adblock=self.server.adblock,limit=MAX_BODY)
            out={"status":"ok","url":rep.url,"http_status":rep.status,"headers":rep.headers,
                 "redirects":rep.redirects,"cache_ttl":rep.cache_ttl,"body":base64.b64encode(rep.body).decode("ascii")}
        except FetchError as exc:
            out={"status":"error","error":exc.code}
        except (OSError,ValueError,TypeError,KeyError):
            out={"status":"error","error":"broker_failed"}
        self.wfile.write(encode(out))

def main():
    if len(sys.argv)!=3:
        return 2
    try:
        config=config_load(sys.argv[1])
        path=Path(sys.argv[2])
        os.umask(0o007)
        domains=DOMAINS|load_snapshot("/usr/local/lib/tethys-search-c005/filter-domains.json")
        transport=Transport(config["profile"],config["dns"],config["extra"],config["tor_proxy"],domains=domains,
                            pool=pool_for(config["profile"]))
        with Broker(path,transport,config["allow"],config["adblock"]) as server:
            path.chmod(0o660)
            server.timeout=1
            while time.monotonic()<transport.budget.end:
                server.handle_request()
        return 0
    except Exception:
        # No traceback, address, URL, response text or credentials in service log.
        print("C005 broker stopped",file=sys.stderr)
        return 1

if __name__=="__main__":
    sys.exit(main())

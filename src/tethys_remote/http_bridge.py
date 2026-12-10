"""HTTP only over root-created Unix sockets; TLS/auth happens in C003 nginx.
Only the trusted nginx worker UID may connect. Separate fixed service UIDs
connect to the accepted local gateway. No TCP listener, no direct root broker.
"""
import json
import os
import pwd
import re
import socket
import sys
import time

from tethys_evidence.gateway_wire import peer_uid,exchange,unique_pairs,bad_constant
from .family_visual import FAMILY_PATHS,FAMILY_HEADER,family_request

GATEWAY="/run/tethys-c008/gateway.sock"
ROLES={"model":("tethys-c008-model","/v1/tool",65536,("execute",)),
       "consent":("tethys-c008-consent","/v1/consent",12*1024*1024,
                  ("attachment_add","attachment_grant","attachment_remove","url_grant"))}
MAX_REPLY=256*1024
MAX_HEADER=16384
TOKEN=re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+\Z")
STATUSES={200:"OK",400:"Bad Request",403:"Forbidden",404:"Not Found",405:"Method Not Allowed",
          413:"Payload Too Large",415:"Unsupported Media Type",502:"Bad Gateway"}

class HttpError(ValueError):
    def __init__(self,status,code):
        super().__init__(code)
        self.status=status
        self.code=code

def left(conn,end):
    timeout=end-time.monotonic()
    if timeout<=0:
        raise HttpError(400,"request_deadline")
    conn.settimeout(timeout)

def read_request(conn,role):
    _,path,limit,actions=ROLES[role]
    end=time.monotonic()+10
    buf=bytearray()
    while b"\r\n\r\n" not in buf:
        if len(buf)>=MAX_HEADER:
            raise HttpError(400,"header_budget")
        left(conn,end)
        data=conn.recv(min(4096,MAX_HEADER-len(buf)))
        if not data:
            raise HttpError(400,"short_header")
        buf.extend(data)
    raw,body=bytes(buf).split(b"\r\n\r\n",1)
    lines=raw.split(b"\r\n")
    if len(lines)>33:
        raise HttpError(400,"header_budget")
    start=lines.pop(0).split(b" ")
    if len(start)!=3 or start[2] not in (b"HTTP/1.0",b"HTTP/1.1"):
        raise HttpError(400,"invalid_request_line")
    if start[0]!=b"POST":
        raise HttpError(405,"method_denied")
    family=start[1]==FAMILY_PATHS[role].encode("ascii")
    if start[1]!=path.encode("ascii") and not family:
        raise HttpError(404,"path_denied")
    headers={}
    for line in lines:
        name,sep,value=line.partition(b":")
        name=name.lower()
        if not sep or not TOKEN.fullmatch(name) or name in headers or any(c<32 and c!=9 or c==127 for c in value):
            raise HttpError(400,"invalid_header")
        headers[name]=value.strip()
    if any(k in headers for k in (b"transfer-encoding",b"content-encoding",b"expect",b"upgrade",b"authorization",b"cookie",b"proxy-authorization")):
        raise HttpError(400,"header_denied")
    if headers.get(b"content-type",b"").lower()!=b"application/json":
        raise HttpError(415,"json_required")
    size=headers.get(b"content-length",b"")
    if not re.fullmatch(rb"[0-9]{1,8}",size):
        raise HttpError(400,"length_required")
    length=int(size)
    if not 1<=length<=limit:
        raise HttpError(413,"request_budget")
    if len(body)>length:
        raise HttpError(400,"trailing_body")
    body=bytearray(body)
    while len(body)<length:
        left(conn,end)
        part=conn.recv(min(65536,length-len(body)))
        if not part:
            raise HttpError(400,"short_body")
        body.extend(part)
    try:
        row=json.loads(body.decode("utf-8"),object_pairs_hook=unique_pairs,parse_constant=bad_constant)
    except (ValueError,UnicodeError,RecursionError):
        raise HttpError(400,"invalid_json") from None
    if family:
        try:
            return family_request(role,headers,row)
        except (ValueError,TypeError,KeyError):
            raise HttpError(403,"family_request_denied") from None
    if FAMILY_HEADER in headers:
        raise HttpError(400,"header_denied")
    if not isinstance(row,dict) or set(row)!={"action","user","chat","request"} or not isinstance(row["request"],dict):
        raise HttpError(400,"invalid_envelope")
    if row["action"] not in actions:
        raise HttpError(403,"role_denied")
    # These are assertions from a trusted authenticated application bridge,
    # never user/chat authentication merely by knowing the ID.
    for name in ("user","chat"):
        if not isinstance(row[name],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",row[name]):
            raise HttpError(400,"invalid_identity")
    return row

def response(conn,status,row):
    data=json.dumps(row,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    if len(data)>MAX_REPLY:
        status=502
        data=b'{"status":"unavailable","error":"reply_budget"}'
    conn.settimeout(5)
    conn.sendall(("HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\nCache-Control: no-store\r\n\r\n"%(status,STATUSES[status],len(data))).encode()+data)

def handle(conn,role,nginx_uid,backend):
    try:
        if peer_uid(conn)!=nginx_uid:
            raise HttpError(403,"peer_denied")
        row=read_request(conn,role)
        result=backend(row)
        if not isinstance(result,dict) or not isinstance(result.get("status"),str):
            raise HttpError(502,"backend_response")
        response(conn,200,result)
    except HttpError as exc:
        try:
            response(conn,exc.status,{"status":"blocked" if exc.status==403 else "invalid_request" if exc.status<500 else "unavailable","error":exc.code})
        except OSError:
            pass
    except Exception:
        try:
            response(conn,502,{"status":"unavailable","error":"bridge_failed"})
        except OSError:
            pass

def main():
    os.umask(0o077)
    try:
        if len(sys.argv)!=2 or sys.argv[1] not in ROLES:
            raise ValueError("role")
        role=sys.argv[1]
        uid=pwd.getpwnam(ROLES[role][0]).pw_uid
        nginx_uid=pwd.getpwnam("www-data").pw_uid
        if uid==0 or nginx_uid==0 or uid==nginx_uid or os.geteuid()!=uid:
            raise ValueError("service_uid")
        if os.environ.get("LISTEN_PID")!=str(os.getpid()) or os.environ.get("LISTEN_FDS")!="1":
            raise ValueError("socket_activation")
        with socket.socket(fileno=3) as listener:
            os.set_inheritable(3,False)
            if listener.family!=socket.AF_UNIX or not listener.getsockopt(socket.SOL_SOCKET,socket.SO_ACCEPTCONN):
                raise ValueError("unix_listener")
            while True:
                conn,_=listener.accept()
                with conn:
                    handle(conn,role,nginx_uid,lambda row:exchange(GATEWAY,row,expected_uid=0,reply_limit=MAX_REPLY,wait=365))
    except Exception:
        sys.stderr.write("c008_remote_bridge_failed\n")
        return 1

if __name__=="__main__":
    sys.exit(main())

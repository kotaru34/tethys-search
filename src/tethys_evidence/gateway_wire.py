"""One request per Unix stream connection. Linux only, no TCP listener."""
import json
import socket
import struct
import time

MAX_REQUEST=12*1024*1024
MAX_REPLY=6*1024*1024
HEADER=struct.Struct("!I")
CREDENTIALS=struct.Struct("3i")

class WireError(ValueError):
    pass

def peer_uid(sock):
    if sock.family!=socket.AF_UNIX:
        raise WireError("unix_required")
    _,uid,_=CREDENTIALS.unpack(sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,CREDENTIALS.size))
    return uid

def unique_pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise WireError("duplicate_key")
        result[k]=v
    return result

def bad_constant(_):
    raise WireError("invalid_number")

def deadline_timeout(sock,end):
    left=end-time.monotonic()
    if left<=0:
        raise WireError("deadline")
    sock.settimeout(left)

def read_exact(sock,size,end):
    data=bytearray()
    while len(data)<size:
        deadline_timeout(sock,end)
        part=sock.recv(min(65536,size-len(data)))
        if not part:
            raise WireError("truncated_frame")
        data.extend(part)
    return bytes(data)

def receive(sock,limit,seconds):
    end=time.monotonic()+seconds
    size=HEADER.unpack(read_exact(sock,HEADER.size,end))[0]
    if not 1<=size<=limit:
        raise WireError("frame_budget")
    data=read_exact(sock,size,end)
    try:
        value=json.loads(data.decode("utf-8"),object_pairs_hook=unique_pairs,parse_constant=bad_constant)
    except (ValueError,UnicodeError,RecursionError) as exc:
        raise WireError("invalid_json") from None
    if not isinstance(value,dict):
        raise WireError("object_required")
    return value

def send(sock,row,limit,seconds):
    if not isinstance(row,dict):
        raise WireError("object_required")
    try:
        data=json.dumps(row,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
    except (ValueError,TypeError,RecursionError):
        raise WireError("invalid_json") from None
    if not 1<=len(data)<=limit:
        raise WireError("frame_budget")
    end=time.monotonic()+seconds
    deadline_timeout(sock,end)
    sock.sendall(HEADER.pack(len(data))+data)

def exchange(path,row,*,expected_uid,reply_limit=MAX_REPLY,wait=365):
    # Authenticate server UID too. A writable socket directory is still
    # prohibited by deployment policy; this check is defense in depth.
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(3)
        conn.connect(path)
        if peer_uid(conn)!=expected_uid:
            raise WireError("server_peer_denied")
        send(conn,row,MAX_REQUEST,10)
        return receive(conn,reply_limit,wait)

def serve_connection(conn,roles,handler,*,request_limit=MAX_REQUEST,reply_limit=MAX_REPLY):
    # Authenticate before reading any client-controlled bytes.
    try:
        role=roles.get(peer_uid(conn))
        if role is None:
            send(conn,{"status":"blocked","error":"peer_denied"},reply_limit,2)
            return
        row=receive(conn,request_limit,10)
        result=handler(role,row)
        send(conn,result,reply_limit,5)
    except (OSError,ValueError,TypeError,RecursionError):
        # No raw exception, request, token or traceback in the response/log.
        try:
            send(conn,{"status":"invalid_request","error":"ipc_request_failed"},reply_limit,2)
        except (OSError,ValueError):
            pass

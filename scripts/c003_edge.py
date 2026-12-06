#!/usr/bin/env python3
"""C003 existing Caddy CT installer. Only an explicit operator invocation mutates it."""
import argparse
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import pwd
import re
import socket
import ssl
import shutil
import stat
import subprocess
import sys
import tempfile

TARGET = Path("/etc/caddy/tethys-search")
IMPORT = "import /etc/caddy/tethys-search/sites.caddy"
FILES = ("ca.pem", "sites.caddy", "SHA256SUMS")

class Gate(RuntimeError):
    pass

def require(ok, label):
    if not ok:
        raise Gate(label)

def run(args, timeout=90):
    p = subprocess.run(args,capture_output=True,timeout=timeout)
    require(p.returncode == 0, Path(args[0]).name + " failed (exit " + str(p.returncode) + ")")
    return p.stdout

def atomic(path, content, mode, uid=0, gid=0):
    fd, tmp = tempfile.mkstemp(prefix=".tethys-c003-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),mode)
            os.fchown(f.fileno(),uid,gid)
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def secure_regular(p, max_size=1024*1024):
    st = p.lstat()
    require(stat.S_ISREG(st.st_mode) and not st.st_mode & 0o022 and st.st_size <= max_size,
            "unsafe or oversized file")
    return st

def bundle_read(bundle):
    raw = {}
    for name in FILES:
        p = bundle/name
        secure_regular(p, 65536)
        raw[name] = p.read_bytes()
    expected = "".join(hashlib.sha256(raw[n]).hexdigest()+"  "+n+"\n" for n in FILES[:2]).encode()
    require(raw["SHA256SUMS"] == expected, "bundle digest mismatch")
    require(b"PRIVATE KEY" not in raw["ca.pem"] and b"BEGIN CERTIFICATE" in raw["ca.pem"],
            "invalid public CA certificate")
    require(b"tls_insecure_skip_verify" not in raw["sites.caddy"] and
            raw["sites.caddy"].count(b"basic_auth {") == 2 and
            raw["sites.caddy"].count(b"tls_trust_pool file") == 2, "unexpected site configuration")
    return raw

def backend_preflight(raw):
    text=raw["sites.caddy"].decode()
    rows=re.findall(r"reverse_proxy https://([0-9.]+):(18443|18444) \{\s+header_up Host ([a-z0-9.-]+)",text)
    require(len(rows)==2 and {p for _,p,_ in rows}=={"18443","18444"}
            and len({ip for ip,_,_ in rows})==1, "invalid backend inventory")
    ctx=ssl.create_default_context(cadata=raw["ca.pem"].decode())
    for ip,port,host in rows:
        addr=ipaddress.IPv4Address(ip)
        require(any(addr in ipaddress.ip_network(n) for n in
                    ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")), "backend not private IPv4")
        path="/" if port=="18443" else "/search?format=json&q=fixture"
        with socket.create_connection((ip,int(port)),timeout=5) as conn:
            with ctx.wrap_socket(conn,server_hostname="tethys-search-backend.invalid") as tls:
                tls.settimeout(5)
                tls.sendall(("GET "+path+" HTTP/1.1\r\nHost: "+host+
                             "\r\nConnection: close\r\n\r\n").encode())
                resp=http.client.HTTPResponse(tls)
                resp.begin()
                require(resp.status==401,"backend source/TLS/auth preflight failed")
                resp.close()

def active_service(caddyfile):
    run(["systemctl","is-active","--quiet","caddy.service"])
    props = run(["systemctl","show","caddy.service","-p","ExecStart","-p","ExecReload","-p","User"])
    require(str(caddyfile).encode() in props and b"User=caddy" in props,
            "Caddy service/config layout not recognized; do not mutate")
    return pwd.getpwnam("caddy").pw_gid

def validate(path):
    run(["caddy","validate","--config",str(path),"--adapter","caddyfile"])

def reload():
    run(["systemctl","reload","caddy.service"])
    run(["systemctl","is-active","--quiet","caddy.service"])

def render_candidate(old):
    text = old.decode()
    require(IMPORT not in text and "tethys-search/sites.caddy" not in text,
            "Tethys import already present")
    return (text.rstrip()+"\n\n# Tethys Search C003 (managed import)\n"+IMPORT+"\n").encode()

def apply(bundle, path):
    require(os.geteuid()==0, "operator sudo required")
    require(not path.is_symlink() and path.is_absolute(), "explicit regular absolute Caddyfile required")
    st = secure_regular(path)
    require(st.st_uid==0, "Caddyfile must be root-owned")
    require(not TARGET.exists() and not TARGET.is_symlink(), "existing Tethys edge state; inspect first")
    require(path.parent == Path("/etc/caddy"), "custom Caddy layout requires manual review")
    gid = active_service(path)
    raw = bundle_read(bundle)
    backend_preflight(raw)
    old = path.read_bytes()
    new = render_candidate(old)
    validate(path)
    # The bundle contains password hashes, not plaintext passwords or private keys.
    TARGET.mkdir(mode=0o750)
    os.chown(TARGET,0,gid)
    TARGET.chmod(0o750)
    swapped = False
    fd, tmp_name = tempfile.mkstemp(prefix=".tethys-candidate-",dir=path.parent)
    os.close(fd)
    candidate = Path(tmp_name)
    try:
        atomic(TARGET/"ca.pem",raw["ca.pem"],0o640,gid=gid)
        atomic(TARGET/"sites.caddy",raw["sites.caddy"],0o640,gid=gid)
        atomic(TARGET/"Caddyfile.before",old,0o600)
        atomic(TARGET/"metadata.json",json.dumps({"path":str(path),"mode":stat.S_IMODE(st.st_mode),
                    "uid":st.st_uid,"gid":st.st_gid,"candidate_sha256":hashlib.sha256(new).hexdigest()}).encode(),0o600)
        atomic(candidate,new,stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid)
        validate(candidate)
        require(path.read_bytes()==old,"Caddyfile changed during staging")
        atomic(path,new,stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid)
        swapped=True
        reload()
        print("C003_EDGE_RELOADED: run VM verify-edge and independent ACL/browser tests")
        return 0
    except Exception:
        if swapped:
            atomic(path,old,stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid)
            try:
                reload()
                print("C003_EDGE_PREVIOUS_CONFIG_RELOADED")
            except Gate:
                print("C003_EDGE_ROLLBACK_RELOAD_FAILED: operator inspection required")
        # Retain hashes and backup under root-controlled directory for diagnosis.
        raise
    finally:
        candidate.unlink(missing_ok=True)

def rollback():
    require(os.geteuid()==0,"operator sudo required")
    meta=json.loads((TARGET/"metadata.json").read_text())
    path=Path(meta["path"])
    active_service(path)
    current=path.read_bytes()
    require(hashlib.sha256(current).hexdigest()==meta["candidate_sha256"],
            "Caddyfile changed since apply; remove only managed import manually")
    old=(TARGET/"Caddyfile.before").read_bytes()
    atomic(path,old,meta["mode"],meta["uid"],meta["gid"])
    try:
        validate(path)
        reload()
    except Exception:
        atomic(path,current,meta["mode"],meta["uid"],meta["gid"])
        reload()
        raise
    print("C003_EDGE_ROLLED_BACK; retained protected backup and hashes")
    return 0

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("apply","rollback"))
    parser.add_argument("--bundle",type=Path)
    parser.add_argument("--caddyfile",type=Path,default=Path("/etc/caddy/Caddyfile"))
    args=parser.parse_args()
    os.umask(0o077)
    try:
        if args.action=="rollback":
            return rollback()
        require(args.bundle is not None,"explicit private bundle required")
        return apply(args.bundle,args.caddyfile)
    except (Gate,OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired,http.client.HTTPException) as exc:
        print("C003_EDGE_FAILED",type(exc).__name__,str(exc) if isinstance(exc,Gate) else "")
        return 1

if __name__=="__main__":
    sys.exit(main())

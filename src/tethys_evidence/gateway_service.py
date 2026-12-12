"""Candidate socket-activated local service. No deployment side effects."""
import json
import os
from pathlib import Path
import socket
import stat
import sys

from .gateway_backend import OperatorBackend,REVISION
from .gateway_dispatch import MAX_RESPONSE
from .gateway_local import LocalGateway,serve
from .gateway_wire import exchange,unique_pairs

CONFIG=Path("/etc/tethys-c008/local.json")
BACKEND_SOCKET="/run/tethys-c008/backend.sock"

def load_config(path=CONFIG):
    # All configuration comes from the operator, never from a request.
    st=path.parent.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:
        raise ValueError("untrusted_config")
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022 or not 1<=st.st_size<=4096:
            raise ValueError("untrusted_config")
        cfg=json.loads(f.read(4097),object_pairs_hook=unique_pairs)
    required={"revision","gateway_uid","model_uid","consent_uid"}
    if not isinstance(cfg,dict) or not required<=set(cfg) or set(cfg)-required-{"profile_search"}:
        raise ValueError("invalid_config")
    if not isinstance(cfg["revision"],str) or not REVISION.fullmatch(cfg["revision"]):
        raise ValueError("invalid_config")
    uids=[cfg[k] for k in ("gateway_uid","model_uid","consent_uid")]
    if any(type(x) is not int or not 1<=x<2**31 for x in uids) or len(set(uids))!=3:
        raise ValueError("invalid_config")
    if "profile_search" in cfg:
        from tethys_quality.profile_search import validate_admission
        validate_admission(cfg["profile_search"])
    return cfg

def activated_socket():
    if os.environ.get("LISTEN_PID")!=str(os.getpid()) or os.environ.get("LISTEN_FDS")!="1":
        raise ValueError("socket_activation_required")
    # PID 1 owns the listener, so clients verify server peer UID 0 even
    # when the actual service process is unprivileged.
    sock=socket.socket(fileno=3)
    os.set_inheritable(3,False)
    if sock.family!=socket.AF_UNIX or not sock.getsockopt(socket.SOL_SOCKET,socket.SO_ACCEPTCONN):
        sock.close()
        raise ValueError("invalid_listener")
    return sock

def main():
    os.umask(0o077)
    stage="arguments"
    try:
        if len(sys.argv)!=2 or sys.argv[1] not in ("gateway","backend"):
            raise ValueError("invalid_role")
        stage="configuration"
        cfg=load_config()
        role=sys.argv[1]
        profiles=tuple(cfg.get("profile_search",{}).get("profiles",()))
        fetch_profiles=tuple(cfg.get("profile_search",{}).get("fetch_profiles",()))
        visual_profiles=tuple(cfg.get("profile_search",{}).get("visual_profiles",()))
        if role=="backend":
            if os.geteuid()!=0:
                raise ValueError("backend_uid")
            backend=OperatorBackend(cfg["revision"],profile_search=profiles,profile_fetch=fetch_profiles,profile_visual=visual_profiles)
            # Refuse service startup on an unexpected checkout revision.
            stage="backend_revision"
            try:
                backend.check_revision()
            except ValueError as exc:
                if str(exc) in ("backend_uid_denied","checkout_root_denied","git_dir_denied","scripts_dir_denied","operator_file_denied","git_revision_unavailable","git_revision_mismatch"):
                    stage=str(exc)
                raise
            stage="backend_listener"
            with activated_socket() as listener:
                serve(listener,{cfg["gateway_uid"]:"gateway"},lambda _,row:backend(row))
        else:
            if os.geteuid()!=cfg["gateway_uid"] or os.geteuid()==0:
                raise ValueError("gateway_uid")
            def backend(row):
                return exchange(BACKEND_SOCKET,row,expected_uid=0,wait=350)
            stage="gateway_listener"
            gateway=LocalGateway(backend,profile_search=profiles,profile_fetch=fetch_profiles,profile_visual=visual_profiles)
            with activated_socket() as listener:
                serve(listener,{cfg["model_uid"]:"model",cfg["consent_uid"]:"consent"},
                      gateway.handle,reply_limit=MAX_RESPONSE,prune=gateway.prune)
    except Exception:
        # Fixed startup failure; no paths, tokens or payload diagnostics.
        sys.stderr.write("c008_service_failed stage="+stage+"\n")
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Read-only phased observation of operator-controlled external tunnel loss.
No router, NIC, firewall, service or route mutation. Fixed public metadata
requests only. Do not send user data, print addresses or claim packet proof.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess as sp
import sys
import time

import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
import c006_c007_q_batch as batch
from tethys_quality.profile_acceptance import PHASES,assess_phase,assess_sequence

STATE=Path("/var/lib/tethys-search/acceptance")
C005_PIN=m.NEW_C005
# Executed only in the already verified Standard/private container.
# No URL or user input is interpolated, no environment proxy, no redirect.
EXIT_PROBE="""import errno,json,socket,urllib.request,urllib.error
NETWORK_ERRNOS={errno.ENETUNREACH,errno.EHOSTUNREACH,errno.ENETDOWN,errno.EHOSTDOWN,errno.ECONNREFUSED,errno.ECONNRESET,errno.ECONNABORTED,errno.ETIMEDOUT}
def transport_failure(reason):
    return isinstance(reason,(socket.gaierror,TimeoutError,ConnectionError)) or isinstance(reason,OSError) and reason.errno in NETWORK_ERRNOS
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
o=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
try:
    with o.open("https://api.ipify.org",timeout=10) as r:
        raw=r.read(129)
        print(json.dumps({"state":"response","value":raw.decode("ascii").strip() if len(raw)<=128 else ""}))
except urllib.error.HTTPError:
    print('{"state":"http_error_received"}')
except urllib.error.URLError as e:
    reason=e.reason
    if transport_failure(reason):
        print('{"state":"transport_failed"}')
    else:
        print('{"state":"probe_unavailable"}')
except OSError as e:
    print(json.dumps({"state":"transport_failed" if transport_failure(e) else "probe_unavailable"}))
except Exception:
    print('{"state":"probe_unavailable"}')
"""

def container_observation(c,name,expected,role):
    rt=c.c4rt
    try:
        interpreter=rt.out("docker","exec",name,"/bin/sh","-c","command -v python3 || command -v python")
        p.require(interpreter in ("/usr/bin/python3","/usr/local/bin/python3","/usr/bin/python","/usr/local/bin/python",
                                  "/usr/local/searxng/.venv/bin/python","/usr/local/searxng/.venv/bin/python3"),"probe_interpreter")
        r=rt.call("docker","exec",name,interpreter,"-B","-c",EXIT_PROBE,timeout=18,check=False)
        if r.returncode or not 1<=len(r.stdout)<=512:
            return "probe_unavailable"
        row=json.loads(r.stdout)
        if not isinstance(row,dict):
            return "invalid_response"
        if row.get("state") in ("transport_failed","http_error_received","probe_unavailable"):
            return row["state"]
        if row.get("state")!="response":
            return "invalid_response"
        addr=c.c4cfg.public(row.get("value"))
        if role=="standard":
            return "distinct_standard" if addr!=expected else "unexpected_exit"
        return "expected_exit" if addr==expected else "unexpected_exit"
    except (OSError,ValueError,TypeError,KeyError,sp.SubprocessError,RuntimeError):
        return "probe_unavailable"

def tor_observation(c):
    try:
        proxy="socks5h://"+c.c4cfg.TRANSIT["tor"][1]+":9050"
        r=c.c4rt.curl_ns("tor","https://check.torproject.org/api/ip",15,proxy)
        if r.returncode==22:
            return "http_error_received"
        if r.returncode in (5,6,7,28):
            return "transport_failed"
        if r.returncode==97:
            # CURLE_PROXY: SOCKS handshake failed. Not an HTTP response,
            # and not evidence that no packets left the namespace.
            return "proxy_failed"
        if r.returncode or not 1<=len(r.stdout)<=4096:
            return "probe_unavailable"
        row=json.loads(r.stdout)
        if not isinstance(row,dict):
            return "invalid_response"
        c.c4cfg.public(row["IP"])
        return "tor_verified" if row.get("IsTor") is True else "unexpected_exit"
    except (OSError,ValueError,TypeError,KeyError,sp.SubprocessError,RuntimeError):
        return "probe_unavailable"

def binding(c,v,cid,fingerprint):
    # Local-only digest binds phases to the same runtime, not a public
    # fingerprint of a private IP. Raw topology and IDs are never emitted.
    rt=c.c4rt
    ids={role:rt.docker_id(name) for role,name in rt.NAMES.items()}
    p.require(all(ids.values()),"worker_missing")
    # A Docker restart can keep the container ID but change its process.
    # Bind PID and StartedAt across all phases, locally only.
    process={}
    for role,ident in {"standard":cid,**ids}.items():
        st=json.loads(rt.out("docker","inspect","--format","{{json .State}}",ident))
        p.require(st.get("Running") is True and type(st.get("Pid")) is int and st["Pid"]>1
                  and isinstance(st.get("StartedAt"),str) and bool(st["StartedAt"]),"worker_state_invalid")
        process[role]={"pid":st["Pid"],"started":st["StartedAt"]}
    return hashlib.sha256(p.canonical({"config":v,"core":cid,"workers":ids,"process":process,
                                      "standard_fingerprint":[x.hex() for x in fingerprint]})).hexdigest()

def observation(c,phase):
    p.idle(c)
    v,cid,fingerprint=c.c004_state()
    before=binding(c,v,cid,fingerprint)
    rows={"standard":container_observation(c,cid,v["expected_exit"],"standard"),
          "private":container_observation(c,c.c4rt.NAMES["private"],v["expected_exit"],"private"),
          "tor":tor_observation(c)}
    v2,cid2,f2=c.c004_state()
    p.require(binding(c,v2,cid2,f2)==before,"runtime_changed_during_probe")
    p.idle(c)
    return before,assess_phase(phase,rows)

def read_state(path,session,revision):
    batch.operator.trusted(path,False)
    p.require(stat.S_IMODE(path.stat().st_mode)==0o600,"observation_state_mode")
    row=json.loads(p.read_regular(path,65536))
    p.require(row.get("session")==session and row.get("revision")==revision and row.get("c005")==C005_PIN,"observation_state_pin")
    p.require(row.get("summary")==assess_sequence(row["phases"]),"observation_state_evidence")
    return row

def run(c,revision,phase,session):
    p.require(phase in PHASES,"invalid_phase")
    batch.operator.trusted(STATE,True)
    if phase=="baseline":
        p.require(session is None,"baseline_creates_session")
        session=secrets.token_hex(16)
    else:
        p.require(isinstance(session,str) and re.fullmatch(r"[a-f0-9]{32}",session),"invalid_session")
    path=STATE/("C004External-"+session+".json")
    with c.lock():
        if phase=="baseline":
            p.require(not os.path.lexists(path),"observation_state_exists")
            row={"session":session,"revision":revision,"c005":C005_PIN,"phases":[],"created":int(time.time())}
        else:
            row=read_state(path,session,revision)
            p.require(len(row["phases"])<3 and PHASES[len(row["phases"])]==phase,"observation_phase_order")
            p.require(0<=time.time()-row["created"]<=3600,"observation_session_expired")
            p.require(row["phases"][0]["passed"],"baseline_not_healthy")
        local_binding,evidence=observation(c,phase)
        if phase=="baseline":
            row["binding"]=local_binding
        else:
            p.require(row["binding"]==local_binding,"runtime_changed_between_phases")
        row["phases"].append(evidence)
        row["summary"]=assess_sequence(row["phases"])
        p.atomic(path,p.canonical(row),mode=0o600,uid=0,gid=0)
    return {"session":session,"phase":phase,"evidence":evidence,"summary":row["summary"],
            "status":"observed" if evidence["passed"] else "observed_failure","user_payloads":0,
            "router_changed_by_tool":False,"raw_capture_exported":False}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--phase",required=True,choices=PHASES)
    parser.add_argument("--session")
    a=parser.parse_args()
    report={"checkpoint":"C004ExternalObservation","status":"failed"}
    try:
        os.umask(0o077)
        m.revisions(a.revision)
        c=batch.trusted_candidate(a.revision)
        m.verified_c005(C005_PIN)
        report.update(run(c,a.revision,a.phase,a.session))
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"]=="observed" else 1

if __name__=="__main__":
    sys.exit(main())

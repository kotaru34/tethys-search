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
# The fixed probe runs in a short-lived container process. Diagnostic output
# consists only of a closed reason vocabulary and the IP (local-only).
EXIT_PROBE="""import errno,json,socket,ssl,urllib.request,urllib.error
NETWORK_ERRNOS={errno.ENETUNREACH,errno.EHOSTUNREACH,errno.ENETDOWN,errno.EHOSTDOWN,errno.ECONNREFUSED,errno.ECONNRESET,errno.ECONNABORTED,errno.ETIMEDOUT}
def classify(reason):
    if isinstance(reason,ssl.SSLCertVerificationError):
        return "probe_unavailable","tls_certificate"
    if isinstance(reason,ssl.SSLError):
        return "probe_unavailable","tls_handshake"
    if isinstance(reason,socket.gaierror):
        return "transport_failed","dns_resolution"
    if isinstance(reason,TimeoutError):
        return "transport_failed","network_timeout"
    if isinstance(reason,ConnectionError) or isinstance(reason,OSError) and reason.errno in NETWORK_ERRNOS:
        return "transport_failed","network_connection"
    return "probe_unavailable","other_runtime"
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def emit(state,reason,**kw):
    print(json.dumps({"state":state,"reason":reason,**kw}))
o=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
try:
    with o.open("https://api.ipify.org",timeout=10) as r:
        raw=r.read(129)
        emit("response","http_response",value=raw.decode("ascii").strip() if len(raw)<=128 else "")
except urllib.error.HTTPError as e:
    emit("http_error_received","http_error",http_status=e.code)
except urllib.error.URLError as e:
    emit(*classify(e.reason))
except OSError as e:
    emit(*classify(e))
except UnicodeError:
    emit("invalid_response","response_encoding")
except Exception:
    emit("probe_unavailable","other_runtime")
"""

# A separate reachability control, not an IP check or a retry against ipify.
# RFC 2606 is already a fixed public fixture of accepted C005.
RFC_PROBE=EXIT_PROBE.replace('https://api.ipify.org','https://www.rfc-editor.org/rfc/rfc2606.html').replace(
    'raw=r.read(129)\n        emit("response","http_response",value=raw.decode("ascii").strip() if len(raw)<=128 else "")',
    'raw=r.read(65537)\n        emit("response","http_response",rfc_marker=bool(b"RFC 2606" in raw or b"RFC2606" in raw))')
REASONS=frozenset(("tls_certificate","tls_handshake","dns_resolution","network_timeout",
    "network_connection","other_runtime","http_error","http_response","response_encoding"))

def result(state,reason,**kw):
    return {"state":state,"reason":reason,**kw}

def container_diagnostic(c,name,expected,role,*,control=False):
    rt=c.c4rt
    stage="interpreter_discovery"
    started=time.monotonic()
    def finish(state,reason,**kw):
        return result(state,reason,elapsed_ms=round((time.monotonic()-started)*1000),**kw)
    try:
        # The already accepted C004 helper discovers Python in the trusted
        # pinned image. Accept safe absolute Python executable paths,
        # including a versioned venv name; never invoke a shell with this path.
        probe=rt.call("docker","exec",name,"/bin/sh","-c","command -v python3 || command -v python",timeout=10,check=False)
        if probe.returncode!=0:
            return finish("probe_unavailable","interpreter_discovery_failed",exit_code=probe.returncode)
        if not 1<=len(probe.stdout)<=256:
            return finish("probe_unavailable","interpreter_output")
        interpreter=probe.stdout.decode("ascii").strip()
        if not re.fullmatch(r"/(?:[A-Za-z0-9_.-]+/)*python(?:3(?:\\.[0-9]+)?)?",interpreter) or ".." in interpreter.split("/"):
            return finish("probe_unavailable","interpreter_path_rejected")
        stage="container_exec"
        r=rt.call("docker","exec",name,interpreter,"-B","-c",RFC_PROBE if control else EXIT_PROBE,timeout=20,check=False)
        if r.returncode:
            return finish("probe_unavailable","container_exec_failed",exit_code=r.returncode)
        if not 1<=len(r.stdout)<=1024:
            return finish("probe_unavailable","probe_output_size")
        stage="response_decode"
        row=json.loads(r.stdout)
        if not isinstance(row,dict) or row.get("reason") not in REASONS:
            return finish("invalid_response","probe_schema")
        state=row.get("state")
        if state in ("transport_failed","http_error_received","probe_unavailable","invalid_response"):
            meta={}
            if type(row.get("http_status")) is int and 100<=row["http_status"]<=599:
                meta["http_status"]=row["http_status"]
            return finish(state,row["reason"],**meta)
        if state!="response":
            return finish("invalid_response","probe_schema")
        if control:
            return finish("page_observed" if row.get("rfc_marker") is True else "invalid_response",
                          "rfc_marker" if row.get("rfc_marker") is True else "rfc_marker_absent")
        stage="exit_validation"
        addr=c.c4cfg.public(row.get("value"))
        if role=="standard":
            state="distinct_standard" if addr!=expected else "unexpected_exit"
        else:
            state="expected_exit" if addr==expected else "unexpected_exit"
        return finish(state,"public_ipv4_response")
    except sp.TimeoutExpired:
        # A local subprocess deadline is not proof of network transport loss.
        return finish("probe_unavailable",stage+"_timeout")
    except (OSError,ValueError,TypeError,KeyError,sp.SubprocessError,RuntimeError,AttributeError) as exc:
        return finish("invalid_response" if stage in ("response_decode","exit_validation") else "probe_unavailable",
                      stage+"_failed")

def container_observation(c,name,expected,role):
    return container_diagnostic(c,name,expected,role)["state"]

CURL_REASONS={5:("transport_failed","proxy_resolution"),6:("transport_failed","dns_resolution"),
    7:("transport_failed","network_connection"),22:("http_error_received","http_error"),
    28:("transport_failed","network_timeout"),35:("probe_unavailable","tls_handshake"),
    51:("probe_unavailable","tls_certificate"),60:("probe_unavailable","tls_certificate"),
    63:("probe_unavailable","response_budget"),77:("probe_unavailable","tls_ca_file"),
    97:("proxy_failed","socks_handshake")}

def tor_diagnostic(c,*,control=False):
    started=time.monotonic()
    def finish(state,reason,**kw):
        return result(state,reason,elapsed_ms=round((time.monotonic()-started)*1000),**kw)
    try:
        proxy="socks5h://"+c.c4cfg.TRANSIT["tor"][1]+":9050"
        url="https://www.rfc-editor.org/rfc/rfc2606.html" if control else "https://check.torproject.org/api/ip"
        # Preserve the accepted curl helper, SOCKS and TLS verification.
        # 25s matches the earlier accepted Tor probe budget.
        r=c.c4rt.curl_ns("tor",url,25,proxy)
        if r.returncode:
            state,reason=CURL_REASONS.get(r.returncode,("probe_unavailable","curl_other"))
            return finish(state,reason,exit_code=r.returncode)
        if not 1<=len(r.stdout)<=(1048576 if control else 4096):
            return finish("invalid_response","probe_output_size",exit_code=0)
        if control:
            marker=b"RFC 2606" in r.stdout or b"RFC2606" in r.stdout
            return finish("page_observed" if marker else "invalid_response",
                          "rfc_marker" if marker else "rfc_marker_absent",exit_code=0)
        try:
            row=json.loads(r.stdout)
            if not isinstance(row,dict) or type(row.get("IsTor")) is not bool:
                return finish("invalid_response","probe_schema",exit_code=0)
            c.c4cfg.public(row["IP"])
        except (ValueError,TypeError,KeyError):
            return finish("invalid_response","exit_validation_failed",exit_code=0)
        return finish("tor_verified" if row["IsTor"] else "unexpected_exit","public_ipv4_response",exit_code=0)
    except sp.TimeoutExpired:
        return finish("probe_unavailable","local_subprocess_timeout")
    except (OSError,ValueError,TypeError,KeyError,sp.SubprocessError,RuntimeError,AttributeError):
        return finish("probe_unavailable","tor_probe_runtime_failed")

def tor_observation(c):
    return tor_diagnostic(c)["state"]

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

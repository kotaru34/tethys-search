#!/usr/bin/env python3
"""C004 current profile acceptance, optional operator-controlled tunnel window.

No changes to interfaces, nftables, routes, router, Docker, systemd or gateway.
Only fixed public metadata/search and one official public onion page.
Never prints addresses, identifiers, packet data or provider content.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess as sp
import sys
import time
import urllib.parse
import c009_acceptance as a
import c004_external_observe as ext
from c006_c007_product_migrate import p
import c006_c007_product_migrate as product
from tethys_quality.profile_acceptance import assess_phase,assess_sequence
from tethys_quality.profile_review import (
    TABLES,fingerprint,default_matches,search_summary,onion_summary,classify)

ONION="http://2gzyxa5ihm7nsggfxnu52rck2vv4rvmdlkiu3zzui5du4xyclen53wid.onion/"
MAX_JSON=4*1024*1024

def object_output(proc,limit=MAX_JSON):
    p.require(proc.returncode==0 and 1<=len(proc.stdout)<=limit,"probe_output")
    return json.loads(proc.stdout)

def inventory(c,v):
    rt,cfg=c.c4rt,c.c4cfg
    checks={}
    for role,ns in cfg.NS.items():
        links=object_output(rt.call("ip","-n",ns,"-j","link","show"))
        expect={"lo","host","transit"} if role in cfg.HOST else {"lo",v["nic"],cfg.TRANSIT["private"][0],cfg.TRANSIT["tor"][0]}
        checks[role+"_interfaces"]={x["ifname"] for x in links}==expect and len(links)==len(expect)
        ipv6=object_output(rt.call("ip","-n",ns,"-j","-6","addr","show"))
        checks[role+"_ipv6_absent"]=isinstance(ipv6,list) and not any(x.get("addr_info") for x in ipv6)
    for role in cfg.HOST:
        checks[role+"_docker_none"]=rt.out("docker","inspect","--format","{{.HostConfig.NetworkMode}}",rt.NAMES[role])=="none"
    def defaults(role):
        return object_output(rt.call("ip","-n",cfg.NS[role],"-j","-4","route","show","default"))
    checks["private_default_transit"]=default_matches(defaults("private"),cfg.TRANSIT["private"][1],"transit")
    checks["uplink_default_dedicated"]=default_matches(defaults("uplink"),v["gateway"],v["nic"])
    checks["tor_no_default"]=defaults("tor")==[]
    # A missing route lookup alone is insufficient; the inventory above
    # must also be present and valid. No actual direct traffic generated.
    checks["tor_no_direct_dns_route"]=rt.call("ip","-n",cfg.NS["tor"],"-4","route","get",v["dns"],check=False).returncode!=0
    checks["tor_no_direct_internet_route"]=rt.call("ip","-n",cfg.NS["tor"],"-4","route","get","1.1.1.1",check=False).returncode!=0
    tables={}
    for role,(family,name,_) in TABLES.items():
        args=("nft","-j","list","table",family,name)
        proc=rt.call(*args) if role=="host" else rt.nex(cfg.NS["uplink" if role=="nat" else role],*args)
        tables[role]=object_output(proc)
    digest=fingerprint(tables)
    checks["scoped_nft_inventory"]=True
    return checks,digest

def local_search(c,role):
    # Root-only host veth endpoint; same installed worker, no profile fallback.
    rt=c.c4rt
    start=time.monotonic()
    try:
        fields={"q":"FreeBSD","engines":"wikipedia","format":"json","language":"en"}
        proc=rt.call("curl","-q","--silent","--show-error","--fail","--ipv4",
                    "--noproxy","*","--proxy","","--connect-timeout","5","--max-time","40",
                    "--max-filesize",str(MAX_JSON),"--data",urllib.parse.urlencode(fields),
                    "http://"+c.c4cfg.HOST[role][2]+":8080/search",timeout=45,check=False)
        row=search_summary(object_output(proc))
    except Exception:
        row={"status":"probe_unavailable","results":0,"attributed":0}
    return row|{"elapsed_ms":round((time.monotonic()-start)*1000)}

def onion(c):
    start=time.monotonic()
    try:
        proxy="socks5h://"+c.c4cfg.TRANSIT["tor"][1]+":9050"
        proc=c.c4rt.nex(c.c4cfg.NS["tor"],"curl","-q","--silent","--show-error","--ipv4",
                "--noproxy","","--proxy",proxy,"--connect-timeout","15","--max-time","40",
                "--max-filesize","1048576","--write-out","\nC004HTTP:%{http_code}",ONION,timeout=45,check=False)
        body,sep,tail=proc.stdout.rpartition(b"\nC004HTTP:")
        status=int(tail) if sep and re.fullmatch(rb"[0-9]{3}",tail) else 0
        result=onion_summary(proc.returncode,status,body if len(body)<=1048576 else b"")
    except Exception:
        status=0
        result="probe_unavailable"
    return {"status":result,"http_status":status,"elapsed_ms":round((time.monotonic()-start)*1000)}

def phase(c,name,expected=None,extra=False):
    with c.lock():
        p.idle(c)
        v,cid,fp=c.c004_state()
        checks,digest=inventory(c,v)
        identity=(ext.binding(c,v,cid,fp),digest,Path("/proc/sys/kernel/random/boot_id").read_text())
        p.require(all(checks.values()),"local_profile_inventory")
        if expected is not None:
            p.require(identity==expected,"profile_runtime_changed_between_phases")
        diagnostics={"standard":ext.container_diagnostic(c,cid,v["expected_exit"],"standard"),
                     "private":ext.container_diagnostic(c,c.c4rt.NAMES["private"],v["expected_exit"],"private"),
                     "tor":ext.tor_diagnostic(c)}
        observations={k:r["state"] for k,r in diagnostics.items()}
        result=assess_phase(name,observations)
        extras={"exit_diagnostics":diagnostics}
        # Independently test a verified profile; a failure of a different
        # profile must not suppress all capability evidence. A failed
        # metadata probe gets one distinct already-approved RFC control.
        # Controls are baseline-only and cannot satisfy an exit gate.
        if extra:
            controls={}
            if observations["standard"] not in ("distinct_standard","unexpected_exit"):
                controls["standard"]=ext.container_diagnostic(c,cid,v["expected_exit"],"standard",control=True)
            if observations["private"] not in ("expected_exit","unexpected_exit"):
                controls["private"]=ext.container_diagnostic(c,c.c4rt.NAMES["private"],v["expected_exit"],"private",control=True)
            if observations["tor"] not in ("tor_verified","unexpected_exit"):
                controls["tor"]=ext.tor_diagnostic(c,control=True)
            extras["rfc_reachability_controls"]=controls
            if observations["private"]=="expected_exit":
                extras["private_search"]=local_search(c,"private")
            else:
                extras["private_search"]={"status":"skipped_exit_unverified"}
            if observations["tor"]=="tor_verified":
                extras["tor_search"]=local_search(c,"tor")
                extras["onion"]=onion(c)
            else:
                extras["tor_search"]={"status":"skipped_exit_unverified"}
                extras["onion"]={"status":"skipped_exit_unverified"}
        v2,cid2,fp2=c.c004_state()
        after,digest2=inventory(c,v2)
        p.require(all(after.values()) and (ext.binding(c,v2,cid2,fp2),digest2,
                    Path("/proc/sys/kernel/random/boot_id").read_text())==identity,"profile_runtime_changed_during_phase")
        p.idle(c)
        return identity,result,checks,extras

def prompt(message,token):
    print(message,file=sys.stderr,flush=True)
    return input().strip()==token

def run(revision,external,report):
    if external:
        p.require(sys.stdin.isatty(),"interactive_terminal_required")
    c,values,old_c003,inv,_,after=a.prepare(revision,report)
    checks=report["checks"]
    identity,base,inventory_checks,extra=phase(c,"baseline",extra=True)
    checks.update(inventory_checks)
    report["phases"].append(base)
    report["capabilities"]=extra
    if external and base["passed"]:
        # User is explicitly in control of the router. No automatic outage
        # and no inferred confirmation. Restore even if a loss probe fails.
        print("Baseline healthy. Stop here unless you have an approved maintenance window and an independent router management path.",file=sys.stderr,flush=True)
        if prompt("To begin manual tunnel testing, type START (anything else skips):","START"):
            report["operator_restore_required"]=True
            try:
                if prompt("Disable ONLY the intended private upstream tunnel on the router. Start router-side capture if available. Type LOSS when it is down:","LOSS"):
                    try:
                        _,loss,_,details=phase(c,"loss",identity)
                        report["loss_diagnostics"]=details["exit_diagnostics"]
                        report["phases"].append(loss)
                    except (Exception,KeyboardInterrupt) as exc:
                        report["loss_error_type"]=type(exc).__name__
                else:
                    report["loss_not_confirmed"]=True
            finally:
                # Restoration must precede all further checks, even on a
                # failed probe. This does not pretend to restore the router.
                if prompt("RESTORE THE ROUTER TUNNEL NOW. Wait for normal routing, then type RESTORED:","RESTORED"):
                    report["operator_restore_required"]=False
                    try:
                        _,recovery,_,details=phase(c,"recovery",identity)
                        report["recovery_diagnostics"]=details["exit_diagnostics"]
                        if len(report["phases"])==2:
                            report["phases"].append(recovery)
                        else:
                            report["recovery_after_incomplete_loss"]=recovery
                    except (Exception,KeyboardInterrupt) as exc:
                        report["recovery_error_type"]=type(exc).__name__
                else:
                    report["recovery_not_confirmed"]=True
        else:
            report["external_window_skipped"]=True
    a.q.check_install(c,a.PRODUCTION,values,old_c003,after,inv)
    checks["installed_after"]=True
    checks["runtime_unchanged"]=product.invariants(c)==inv
    report["sequence"]=assess_sequence(report["phases"])
    report["status"]=classify(report["phases"],checks,external)
    if report.get("operator_restore_required"):
        report["status"]="operator_restore_required"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--revision",required=True)
    parser.add_argument("--external-window",action="store_true")
    args=parser.parse_args()
    report={"checkpoint":"C004ProfileReview","revision":args.revision,
            "production_revision":a.PRODUCTION,"status":"profile_review_failed",
            "checks":{},"phases":[],"router_changed_by_tool":False,"router_packet_evidence":"pending",
            "gateway_private_tor_admitted":False,"reboot_docker_lifecycle":"pending",
            "scope":"read_only_current_inventory_and_fixed_public_endpoint_observations"}
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        fd=os.open(product.LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(args.revision,args.external_window,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        if report.get("operator_restore_required"):
            report["status"]="operator_restore_required"
            print("Restore the private router tunnel manually before leaving this maintenance window.",file=sys.stderr,flush=True)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("profile_baseline_observed_external_gates_pending",
        "external_observation_ready_packet_evidence_pending") else 1

if __name__=="__main__":
    sys.exit(main())

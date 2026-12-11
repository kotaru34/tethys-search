#!/usr/bin/env python3
"""Guarded C003/C006/C008 migration from accepted Q20; no C005 or C004 mutation.

Use only an exact reviewed candidate in the existing operator checkout.
Quiesce normal users during the maintenance window. No credentials in
receipts, no automatic provider uploads, no automatic clearing of faults.
"""
import argparse
import contextlib
import io
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import sys
import traceback

import c006_c007_q14_migrate as m
import c006_c007_q_promote as p
import c006_c007_q_batch as batch
import c006_c007_gateway_install as local
import c006_c007_remote_install as remote
from tethys_quality.product_migration import (OLD_EVIDENCE,OLD_TRANSPORT,C005,
    FILES,transition,validate_known_state,invariant_changes)

STATE=Path("/var/lib/tethys-search/acceptance")
LOCK=Path("/run/tethys-search-product-migration.lock")
Q20=STATE/"C008Q20-state/result.json"
ASSETS=("index.html","app.js","app.css")
OK=("inspection_ready","product_runtime_ready_native_and_browser_review_pending","rolled_back","verified")
ROOT=batch.ROOT

def state_dir(revision):
    p.require(re.fullmatch(r"[a-f0-9]{40}",revision) is not None,"invalid_revision")
    return STATE/("C008Product-"+revision[:12]+"-state")

def paths(c):
    return {"settings":c.base.STATE/"core-config/settings.yml","local_config":p.CONFIG,
            "local_manifest":p.MANIFEST,"ingress":remote.NGINX,"remote_manifest":remote.MANIFEST}

def read_files(c):
    # The pinned SearXNG entrypoint can change the owner of its mounted
    # settings. Reuse the accepted Q17 settings reader; other files must
    # still pass the root-owned manifest reader. No ownership changes.
    return {k:(p.read_regular(v,65536) if k=="settings" else remote.inspect.read(v,65536))
            for k,v in paths(c).items()}

def baseline():
    values,old_c003,old_remote=remote.baseline()
    return values,old_c003,old_remote

def invariants(c):
    return m.invariants(c)|{"firewall":p.sha(remote.firewall_snapshot())}

def verify_fixed(c,expected):
    p.require(not invariant_changes(expected,invariants(c),expected["settings"],expected["ingress"]),"runtime_invariant_drift")
    p.clean_repo(m.C005,C005)
    verify_c005_locked(c)
    p.idle(c)

def verify_c005_locked(c):
    # The caller already holds the exact accepted C005 operator lock.
    # c005.py's CLI also acquires that non-reentrant flock, so spawning
    # its verify action here would always fail before reaching verify().
    # Run the identical trusted verification function in this process;
    # outside the lock we still use the existing independent CLI check.
    p.require(Path(c.__file__).resolve()==m.C005/"scripts/c005.py","c005_module_path")
    output=io.StringIO()
    with contextlib.redirect_stdout(output):
        code=c.verify()
    raw=output.getvalue()
    p.require(code==0 and 1<=len(raw)<=65536,"c005_verification")
    result=json.loads(raw)
    p.require(isinstance(result,dict) and result.get("acceptance_revision")==C005
              and result.get("status")=="local_fetch_ready_external_gates_pending","c005_verification")

def rollback_candidate(revision):
    # m.revisions() has already verified the reviewed candidate checkout,
    # C005 ancestry and unchanged source parity. Recovery must not require
    # a running core before restoring its exact known settings.
    p.clean_repo(m.C005,C005)
    c=m.open_c005()
    manifest=c.installed()
    receipt=c.read_json(c.RECEIPT)
    p.require(receipt.get("revision")==manifest["revision"] and
              receipt.get("acceptance_revision")==C005 and
              receipt.get("status")=="local_fetch_ready_external_gates_pending",
              "c005_receipt_not_accepted")
    p.require(all(not c.unit_active(u) for role in c.PROFILES for u in c.unit_names(role)),
              "c005_stale_runtime")
    p.idle(c)
    # No worker or network call here. restore() checks exact before/after
    # bytes, core identity and unchanged firewall/listeners before switching.
    return c

def sockets_gate():
    for unit in (*p.SOCKETS,*remote.SOCKETS):
        p.require(remote.prop(unit,"ActiveState")=="active" and
                  remote.prop(unit,"UnitFileState")=="enabled","socket_inventory")

def quiescent(c):
    p.idle(c)
    # Refuse established bridge/gateway connections; do not terminate
    # a running operator job to make migration proceed.
    raw=m.command("ss","-H","-x","state","established",timeout=10).stdout.decode()
    names=("/run/tethys-c008-remote/model.sock","/run/tethys-c008-remote/consent.sock",
           "/run/tethys-c008/gateway.sock","/run/tethys-c008/backend.sock")
    p.require(not any(name in raw for name in names),"client_connections_active")

def freeze(c):
    quiescent(c)
    p.system("stop",*remote.SOCKETS)
    quiescent(c)
    p.system("stop",*remote.SERVICES)
    p.pause(c)
    quiescent(c)

def resume(c):
    p.idle(c)
    p.resume()
    p.system("start",*remote.SOCKETS)

def old_receipt():
    r=json.loads(remote.inspect.read(Q20,65536))
    p.require(r.get("revision")==OLD_EVIDENCE and r.get("status")=="lookup_runtime_ready_native_update_pending",
              "accepted_q20_receipt_required")
    checks=r.get("checks",{})
    tls=r.get("tls_checks",{})
    p.require(bool(checks) and bool(tls) and all(v is True for v in checks.values()) and all(v is True for v in tls.values()),
              "accepted_q20_checks_required")

def preflight(c,revision):
    p.clean_repo(p.LOCAL,OLD_EVIDENCE)
    p.clean_repo(p.REMOTE,OLD_TRANSPORT)
    p.clean_repo(m.C005,C005)
    old_receipt()
    local.load_install(OLD_EVIDENCE)
    values,old_c003,old_remote=baseline()
    remote.load_install(OLD_TRANSPORT,old_c003,old_remote)
    sockets_gate()
    quiescent(c)
    before=read_files(c)
    after=transition(before,revision,old_c003,values[2],values[0])
    inv=invariants(c)
    p.require(inv["settings"]==p.sha(before["settings"]) and inv["ingress"]==p.sha(before["ingress"]),"state_snapshot_drift")
    return values,old_c003,before,after,inv

def cse_before():
    # The diagnostic emits only fixed classifications and aggregates.
    r=m.command("/usr/bin/python3","-B",str(ROOT/"scripts/c003_cse_diagnostics.py"),timeout=25,check=False)
    if r.returncode not in (0,1) or not 1<=len(r.stdout)<=65536:
        return {"status":"unavailable","error":"diagnostic_protocol"}
    value=json.loads(r.stdout)
    p.require(value.get("checkpoint")=="C003-cse-diagnostics","diagnostic_protocol")
    return value

def save(directory,revision,before,after,inv,diagnostic):
    p.require(not os.path.lexists(directory),"migration_state_exists")
    batch.operator.trusted(STATE,True)
    directory.mkdir(mode=0o700)
    for k in FILES:
        p.atomic(directory/(k+".before"),before[k],mode=0o600,uid=0,gid=0)
        p.atomic(directory/(k+".after"),after[k],mode=0o600,uid=0,gid=0)
    meta={"revision":revision,"old_evidence":OLD_EVIDENCE,"old_transport":OLD_TRANSPORT,
          "c005":C005,"invariants":inv,"before":{k:p.sha(v) for k,v in before.items()},
          "after":{k:p.sha(v) for k,v in after.items()}}
    p.atomic(directory/"cse-before.json",p.canonical(diagnostic),mode=0o600,uid=0,gid=0)
    p.atomic(directory/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)
    return meta

def load(directory,revision,values,old_c003):
    batch.operator.trusted(directory,True)
    p.require(stat.S_IMODE(directory.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(remote.inspect.read(directory/"metadata.json",65536))
    p.require(meta["revision"]==revision and meta["old_evidence"]==OLD_EVIDENCE
              and meta["old_transport"]==OLD_TRANSPORT and meta["c005"]==C005,"backup_revision")
    sets=[]
    for label in ("before","after"):
        data={k:remote.inspect.read(directory/(k+"."+label),65536) for k in FILES}
        p.require({k:p.sha(v) for k,v in data.items()}==meta[label],"backup_file_hashes")
        sets.append(data)
    before,after=sets
    p.require(after==transition(before,revision,old_c003,values[2],values[0]),"backup_transition")
    return meta,before,after

def transfer(revision):
    m.transfer_pins(p.LOCAL,ROOT,C005,revision)
    m.command("git","-C",str(p.REMOTE),"fetch","--no-tags",str(ROOT),revision,timeout=60)
    m.command("git","-C",str(p.REMOTE),"cat-file","-e",revision+"^{commit}")
    for path in (p.LOCAL,p.REMOTE):
        p.require(not m.git(path,"diff","--name-only",OLD_EVIDENCE,revision,"--","deploy/c008","deploy/c008-remote","deploy/fetch","deploy/searxng"),"unit_or_base_change")

def import_remote():
    for role in remote.ROLES:
        code="import sys; sys.path.insert(0,sys.argv[1]); import tethys_remote.http_bridge"
        result=m.command("/usr/sbin/runuser","-u","tethys-c008-"+role,"--","/usr/bin/python3","-I","-B","-c",code,str(p.REMOTE/"src"),timeout=20,check=False)
        p.require(result.returncode==0,"remote_import_failed")

def asset_access():
    # Only inspect exact tracked static assets. Do not chmod arbitrary paths.
    for path in (p.REMOTE/"deploy",p.REMOTE/"deploy/family-visual"):
        batch.operator.trusted(path,True)
    for name in ASSETS:
        asset=p.REMOTE/"deploy/family-visual"/name
        batch.operator.trusted(asset,False)
        p.require(asset.stat().st_size<=65536,"family_asset_budget")
        p.require(m.command("/usr/sbin/runuser","-u","www-data","--","/usr/bin/test","-r",str(asset),timeout=10,check=False).returncode==0,"family_asset_unreadable")

def core_settings_gate(data,*,old=False):
    # The core bind-mount is a directory. Verify the *running* container
    # loaded the new settings, not merely that the host file was replaced.
    from tethys_quality.policy import extended_memberships,EXTENDED_POOLS
    status,mime,body=batch.baseline_request("/",timeout=10)
    p.require(status==200 and mime=="text/html" and b"Tethys Search" in body,"core_html_gate")
    p.require((b'href="/reverse-image"' in body)!=old,"core_footer_gate")
    status,mime,raw=batch.baseline_request("/config",timeout=10)
    p.require(status==200 and mime=="application/json","core_config_gate")
    config=json.loads(raw)
    p.require(extended_memberships(config)=={k:sorted(v) for k,v in EXTENDED_POOLS.items()},"core_category_gate")
    from tethys_quality.policy import installed_video_pool
    expected=set(installed_video_pool(json.loads(data["settings"])))
    rows=config.get("engines",[])
    active={row.get("name") for row in rows if isinstance(row,dict) and row.get("enabled") is True}
    p.require(expected<=active,"core_video_gate")

def install_files(c,data,*,old=False):
    for k,path in paths(c).items():
        p.atomic(path,data[k])
    p.restart_core(c)
    core_settings_gate(data,old=old)
    remote.reload_nginx()

def verify_installed(c,revision,values,old_c003,data,meta,*,old=False):
    want_e=OLD_EVIDENCE if old else revision
    want_r=OLD_TRANSPORT if old else revision
    p.clean_repo(p.LOCAL,want_e)
    p.clean_repo(p.REMOTE,want_r)
    p.clean_repo(m.C005,C005)
    p.require(read_files(c)==data,"installed_bytes_drift")
    local.load_install(want_e)
    remote.load_install(want_r,old_c003,data["ingress"])
    p.require(not invariant_changes(meta["invariants"],invariants(c),p.sha(data["settings"]),p.sha(data["ingress"])),"unrelated_runtime_changed")
    m.verified_c005(C005)
    p.idle(c)
    sockets_gate()
    core_settings_gate(data,old=old)

def local_visual_gate(report):
    # No image or provider request. Check actual grant admission and ownership
    # on the accepted Unix gateway with a deliberately unconsumed grant.
    user="product_"+secrets.token_hex(8)
    row={"profile":"standard","url":"https://example.org/image.jpg","mode":"visual_similarity","providers":["yandex_cbir"]}
    grant=local.client(local.CONSENT,"url_grant",row,user)
    p.require(grant.get("status")=="ok" and isinstance(grant.get("consent_id"),str),"url_grant_failed")
    execute=row|{"operation":"reverse_image","consent_id":grant["consent_id"]}
    wrong=local.client(local.MODEL,"execute",execute,user,"other")
    denied=local.client(local.MODEL,"url_grant",row,user)
    invalid=local.client(local.CONSENT,"url_grant",row|{"url":"http://example.org/image.jpg"},user)
    checks=report["checks"]
    checks["url_grant"]=True
    checks["url_grant_cross_chat_denied"]=wrong.get("status")=="invalid_request"
    checks["model_cannot_grant_url"]=denied.get("status")=="blocked"
    checks["unsafe_url_denied"]=invalid.get("status")=="invalid_request"
    p.require(all(checks.values()),"visual_url_gate")

def static_gate(values,report,*,old=False):
    # Only local TLS, with no user query or upload. Anonymous route behavior
    # confirms reload; authenticated page and browser capture are separate.
    import http.client
    import ssl
    import time
    host,_,family,_=values
    ctx=ssl.create_default_context(cafile=str(remote.STATE/"ca.pem"))
    def call(path,method="GET",origin=None):
        headers={"Host":family,"Connection":"close"}
        if origin is not None:
            headers["Origin"]=origin
        conn=http.client.HTTPSConnection(host,18443,timeout=5,context=ctx,source_address=("127.0.0.1",0))
        try:
            if method=="POST":
                headers["Content-Type"]="application/json"
            conn.request(method,path,body=b"{}" if method=="POST" else None,headers=headers)
            res=conn.getresponse()
            res.read(4096)
            return res.status,res.getheader("Content-Security-Policy","")
        finally:
            conn.close()
    # Candidate static location adds strict CSP even on 401. Old proxy
    # catchall does not have that header. This is a bounded readiness check.
    for _ in range(20):
        status,csp=call("/reverse-image")
        if status==401 and ("img-src 'none'" in csp)!=old:
            break
        time.sleep(.5)
    else:
        raise RuntimeError("family_reload_unconfirmed")
    checks=report["checks"]
    checks["family_anonymous_denied"]=True
    if not old:
        checks["family_cross_origin_denied"]=call("/reverse-image/consent","POST","https://example.org")[0]==403
        checks["native_proxy_paths_denied"]=all(call(path)[0]==404 for path in ("/image","/image_proxy","/favicon_proxy","/stats/errors","/metrics"))
    p.require(all(checks.values()),"family_ingress_gate")

def restore(c,revision,directory,report):
    values,old_c003,_=baseline()
    meta,before,after=load(directory,revision,values,old_c003)
    for path,prior in ((p.LOCAL,OLD_EVIDENCE),(p.REMOTE,OLD_TRANSPORT)):
        head=m.git(path,"rev-parse","HEAD")
        p.require(head in (prior,revision),"unrelated_revision")
        p.clean_repo(path,head)
    validate_known_state(read_files(c),before,after)
    # A bad new setting may prevent the core from becoming ready. Check
    # the exact retained container identity even when stopped, and permit
    # only loss of its existing loopback listener. No unrelated drift.
    expected=meta["invariants"]
    ids=c.base.compose("ps","-a","-q","core").splitlines()
    p.require(ids==[expected["core"]],"rollback_core_identity_changed")
    now={"settings":p.sha(p.read_regular(paths(c)["settings"])),
         "secret":p.sha(p.read_regular(c.base.STATE/"secret.env")),
         "ingress":p.sha(p.read_regular(remote.NGINX)),
         "core":ids[0],"tcp":batch.listeners(),"firewall":p.sha(remote.firewall_snapshot())}
    want=expected|{"settings":now["settings"],"ingress":now["ingress"]}
    if now["tcp"]!=want["tcp"]:
        from collections import Counter
        missing=Counter(want["tcp"])-Counter(now["tcp"])
        added=Counter(now["tcp"])-Counter(want["tcp"])
        p.require(not added and missing==Counter({"127.0.0.1:8080":1}),"rollback_listener_drift")
        want["tcp"]=now["tcp"]
    p.require(now==want,"unrelated_runtime_changed")
    p.clean_repo(m.C005,C005)
    freeze(c)
    with c.lock():
        quiescent(c)
        validate_known_state(read_files(c),before,after)
        p.checkout(p.LOCAL,OLD_EVIDENCE)
        p.checkout(p.REMOTE,OLD_TRANSPORT)
        p.require(all(p.import_check(p.LOCAL).values()),"rollback_import_failed")
        import_remote()
        install_files(c,before,old=True)
        # Full accepted C005 verification only after old core is ready,
        # and before reopening admission, under the same operator lock.
        verify_c005_locked(c)
    m.operator_gate({})
    resume(c)
    # Separate rollback checks from any failed candidate checks.
    rb={"checks":{}}
    static_gate(values,rb,old=True)
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"private","query":"fixture"},"rollback_"+secrets.token_hex(8))
    rb["checks"]["private_denied"]=r.get("status")=="blocked"
    p.require(all(rb["checks"].values()),"rollback_gateway_failed")
    verify_installed(c,revision,values,old_c003,before,meta,old=True)
    report["rollback_checks"]=rb["checks"]

def run(action,revision,report):
    stage="preflight"
    c=None
    frozen=mutated=backed_up=False
    directory=state_dir(revision)
    try:
        m.revisions(revision)
        p.require(not m.git(ROOT,"diff","--name-only",OLD_EVIDENCE,revision,"--","deploy/c008","deploy/c008-remote","deploy/fetch","deploy/searxng"),"unit_or_base_change")
        c=rollback_candidate(revision) if action=="rollback" else batch.trusted_candidate(revision)
        if action=="rollback":
            stage="rollback"
            restore(c,revision,directory,report)
            report["status"]="rolled_back"
        elif action=="verify":
            values,old_c003,_=baseline()
            meta,before,after=load(directory,revision,values,old_c003)
            verify_installed(c,revision,values,old_c003,after,meta)
            core_settings_gate(after)
            static_gate(values,report)
            report["status"]="verified"
        else:
            values,old_c003,before,after,inv=preflight(c,revision)
            report["cse_before"]=cse_before()
            report["checks"]["accepted_baseline"]=True
            report["checks"]["candidate_transition"]=True
            if action=="inspect":
                report["status"]="inspection_ready"
                return
            stage="transfer"
            transfer(revision)
            stage="backup"
            meta=save(directory,revision,before,after,inv,report["cse_before"])
            backed_up=True
            stage="freeze"
            frozen=True
            freeze(c)
            stage="switch"
            with c.lock():
                quiescent(c)
                verify_fixed(c,inv)
                p.require(read_files(c)==before,"state_snapshot_drift")
                mutated=True
                p.checkout(p.LOCAL,revision)
                p.checkout(p.REMOTE,revision)
                p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
                import_remote()
                asset_access()
                m.command("/usr/sbin/nginx","-t","-c",str(directory/"ingress.after"),timeout=20)
                install_files(c,after)
            stage="operator_gate"
            m.operator_gate(report)
            resume(c)
            frozen=False
            stage="local_url_gate"
            local_visual_gate(report)
            stage="family_ingress_gate"
            static_gate(values,report)
            stage="existing_acceptance"
            m.live_probe(revision,report)
            stage="postflight"
            report["checks"]["remote_isolation"]=remote.services_ok()
            report["checks"]["core_loaded_product_settings"]=True
            report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
            p.require(all(report["checks"].values()),"product_acceptance_failed")
            verify_installed(c,revision,values,old_c003,after,meta)
            report["status"]="product_runtime_ready_native_and_browser_review_pending"
            p.atomic(directory/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status="migration_failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,(RuntimeError,ValueError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        report["frames"]=[{"file":Path(x.filename).name,"function":x.name,"line":x.lineno} for x in traceback.extract_tb(exc.__traceback__)[-4:]]
        if mutated and c is not None:
            try:
                restore(c,revision,directory,report)
                report["rollback"]="restored"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
                if isinstance(rb,(RuntimeError,ValueError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(rb)):
                    report["rollback_error"]=str(rb)
        elif frozen and c is not None and not os.path.lexists(p.FAULT):
            try:
                resume(c)
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"
        if backed_up:
            # Keep the first failure receipt separate from successful apply
            # and from the immutable before/after state bundle.
            try:
                failure=directory/"failure.json"
                p.require(not os.path.lexists(failure),"failure_receipt_exists")
                report["failure_receipt_written"]=True
                p.atomic(failure,p.canonical(report),mode=0o600,uid=0,gid=0)
            except Exception:
                report["failure_receipt_written"]=False

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("inspect","apply","verify","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008Product","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        fd=os.open(LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(args.action,args.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(RuntimeError,ValueError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,ensure_ascii=True,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in OK else 1

if __name__=="__main__":
    sys.exit(main())

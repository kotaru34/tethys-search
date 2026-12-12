#!/usr/bin/env python3
"""Install expanded C004 engine settings with a fresh verified runtime seal."""
import argparse
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import sys
import time
import c005_profile_fetch_migrate as fetch
import c004_profile_quality_migrate as quality
import c004_external_observe as ext
import c006_c007_product_migrate as product
from c006_c007_product_migrate import p,m,batch,local,remote
from tethys_quality.profile_worker_migration import OLD,rebind,worker_candidates,validate_known,network_fingerprint
from tethys_quality.profile_engines import EXTRA_ENGINES,configured_engines
from tethys_quality.profile_search import runtime_seal,seal_matches,POOLS,PROFILES
from tethys_quality.profile_review import inventory
from tethys_quality.product_migration import FILES
from tethys_quality.profile_fetch_migration import C005_NEW
from tethys_quality.profile_fetch_acceptance import observe,TOR_HOME

ROOT=batch.ROOT
REQUIRED={"accepted_baseline","ahmia_scope","family_anonymous_denied","family_cross_origin_denied",
    "local_service_isolation","native_proxy_paths_denied","no_guard_fault","private_onion_denied",
    "private_rfc","seal_current","tor_local_denied","tor_onion","tor_rfc"}
RUNTIME={"src/tethys_quality/profile_engines.py","src/tethys_quality/profile_search.py",
    "src/tethys_quality/profile_worker_migration.py","scripts/c004_profile_workers_migrate.py",
    "scripts/c009_core_registry.py","deploy/open-webui/registry_check.py",
    "deploy/open-webui/profile_smoke.py","deploy/open-webui/product_check.py"}

def directory(rev):
    p.require(re.fullmatch(r"[a-f0-9]{40}",rev) is not None,"invalid_revision")
    return product.STATE/("C004Workers-"+rev[:12]+"-state")

def revisions(rev):
    p.require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    p.clean_repo(ROOT,rev)
    p.source_access(ROOT)
    p.require(not m.git(ROOT,"diff","--name-only",C005_NEW,rev,"--",*m.PARITY),"c005_source_parity")
    changes=set(m.git(ROOT,"diff","--name-only",OLD,rev).splitlines())
    p.require("scripts/c004_profile_workers_migrate.py" in changes and all(x in RUNTIME or x in ("README.md","CHECKPOINT.md") or x.startswith(("docs/","tests/",".github/workflows/")) for x in changes),"profile_worker_scope")
    p.clean_repo(m.C005,C005_NEW)

def accepted(c):
    values,old_c003,inv,older=fetch.accepted(c)
    path=fetch.directory(OLD)
    _,before,_,receipt=fetch.load(path,OLD,older,inv)
    r=json.loads(remote.inspect.read(path/"result.json",65536))
    checks=r.get("checks",{})
    p.require(r.get("revision")==OLD and r.get("status")=="profile_fetch_ready_native_update_pending" and set(checks)==REQUIRED and all(v is True for v in checks.values()),"accepted_fetch_receipt")
    p.require(fetch.read_receipt(c)==receipt,"c005_receipt_drift")
    return values,old_c003,inv,before,receipt

def worker_paths(c):
    c.trusted(c.c4rt.STATE,True)
    result={}
    for role in PROFILES:
        c.trusted(c.c4rt.STATE/role,True)
        folder=c.c4rt.STATE/role/"settings"
        st=folder.lstat()
        p.require(stat.S_ISDIR(st.st_mode) and not st.st_mode&0o022,"worker_settings_directory")
        result[role]=folder/"settings.yml"
    return result

def read_workers(c):
    return {role:p.read_regular(path,65536) for role,path in worker_paths(c).items()}

def original_workers(c):
    import c003_config
    template=(c.base.DEPLOY/"settings.wikidata.yml.example").read_text()
    original=c003_config.settings_candidate(template)
    return {role:c.c4cfg.settings(original,role).encode() for role in PROFILES}

def fixed(c):
    # The supervisor, namespace construction and credentials are independent
    # of engine membership. Compare installed code to the accepted checkout.
    lib=Path("/usr/local/lib/tethys-search-c004")
    unit=Path("/etc/systemd/system")/c.C004_SERVICE
    c.trusted(lib,True)
    files={"unit":unit,"runtime":c.c4rt.STATE/"runtime.json"}
    for mod in (c.c4rt,c.c4cfg):
        path=lib/Path(mod.__file__).name
        p.require(remote.inspect.read(path,65536)==Path(mod.__file__).read_bytes(),"c004_runtime_source_drift")
        files[path.name]=path
    for role in PROFILES:
        files[role+"_secret"]=c.c4rt.STATE/role/"secret.env"
    return {key:p.sha(remote.inspect.read(path,65536)) for key,path in files.items()}

def network(c):
    v,cid,_=c.c004_state()
    checks,digest=inventory(c,v)
    p.require(all(checks.values()),"profile_network_inventory")
    addresses={role:json.loads(c.c4rt.out("ip","-n",ns,"-j","-4","addr","show")) for role,ns in c.c4cfg.NS.items()}
    routes={role:json.loads(c.c4rt.out("ip","-n",ns,"-j","-4","route","show","table","all")) for role,ns in c.c4cfg.NS.items()}
    return network_fingerprint(v,digest,addresses,routes)

def worker_config(c,role,expected):
    endpoint=c.c4cfg.HOST[role][2]
    conn=http.client.HTTPConnection(endpoint,8080,timeout=10)
    try:
        conn.request("GET","/config",headers={"Accept":"application/json","Connection":"close"})
        res=conn.getresponse()
        data=res.read(1024*1024+1)
        p.require(res.status==200 and res.getheader("Content-Type","").split(";",1)[0]=="application/json" and 1<=len(data)<=1024*1024,"worker_config_response")
        rows=json.loads(data)["engines"]
        p.require(isinstance(rows,list) and all(isinstance(x,dict) for x in rows),"worker_config_schema")
        names={x["name"]:x for x in rows}
        expected_names=set(configured_engines(expected.decode()))
        p.require(len(names)==len(rows) and set(names)==expected_names,"worker_engine_inventory")
        additions=expected_names.intersection(EXTRA_ENGINES)
        p.require(all(names[name].get("enabled") is True for name in additions),"worker_engine_disabled")
        return {"engines":len(names),"expanded_enabled":len(additions)}
    finally:
        conn.close()

def validate_runtime(c,workers,fixed_hash,network_hash,report):
    p.require(fixed(c)==fixed_hash and read_workers(c)==workers,"worker_runtime_drift")
    p.require(network(c)==network_hash,"profile_network_changed")
    before=runtime_seal(c)
    v,cid,_=c.c004_state()
    states={"standard":ext.container_diagnostic(c,cid,v["expected_exit"],"standard")["state"],
            "private":ext.container_diagnostic(c,c.c4rt.NAMES["private"],v["expected_exit"],"private")["state"],
            "tor":ext.tor_diagnostic(c)["state"]}
    report["exits"]=states
    p.require(states=={"standard":"distinct_standard","private":"expected_exit","tor":"tor_verified"},"profile_exit_unverified")
    report["workers"]={role:worker_config(c,role,workers[role]) for role in PROFILES}
    p.require(runtime_seal(c)==before and network(c)==network_hash,"profile_runtime_changed")
    return before

def save(path,rev,before,workers,candidate,receipt,inv,fixed_hash,network_hash):
    p.require(not os.path.lexists(path),"migration_state_exists")
    batch.operator.trusted(product.STATE,True)
    path.mkdir(mode=0o700)
    for k,data in (before|{"c005_receipt":receipt}).items():
        p.atomic(path/(k+".before"),data,mode=0o600,uid=0,gid=0)
    for role in PROFILES:
        for label,rows in (("before",workers),("after",candidate)):
            p.atomic(path/(role+"."+label),rows[role],mode=0o600,uid=0,gid=0)
    meta={"old":OLD,"new":rev,"invariants":inv,"fixed":fixed_hash,"network":network_hash,
          "before":{k:p.sha(v) for k,v in (before|{"c005_receipt":receipt}).items()},
          "workers":{label:{k:p.sha(v) for k,v in rows.items()} for label,rows in (("before",workers),("after",candidate))}}
    p.atomic(path/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)

def load(path,rev,before,receipt,inv,c):
    batch.operator.trusted(path,True)
    p.require(stat.S_IMODE(path.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(remote.inspect.read(path/"metadata.json",65536))
    p.require(meta["old"]==OLD and meta["new"]==rev and meta["invariants"]==inv,"backup_revision")
    for k,value in (before|{"c005_receipt":receipt}).items():
        data=remote.inspect.read(path/(k+".before"),65536)
        p.require(data==value and p.sha(data)==meta["before"][k],"backup_file_hash")
    sets=[]
    for label in ("before","after"):
        rows={role:remote.inspect.read(path/(role+"."+label),65536) for role in PROFILES}
        p.require({k:p.sha(v) for k,v in rows.items()}==meta["workers"][label],"backup_worker_hash")
        sets.append(rows)
    original,candidate=sets
    p.require(original==original_workers(c) and candidate==worker_candidates(original),"backup_worker_transition")
    return meta,original,candidate

def known_gateway(path,before,rev):
    states=[before]
    for label,pin in (("candidate",rev),("restored",OLD)):
        f=path/(label+".json")
        if os.path.lexists(f):
            row=json.loads(remote.inspect.read(f,65536))
            p.require(set(row)=={"revision","seal"} and row["revision"]==pin,"rebind_journal")
            states.append(rebind(before,pin,row["seal"]))
    return states

def transfer(rev):
    for path in (p.LOCAL,p.REMOTE):
        m.command("git","-C",str(path),"fetch","--no-tags",str(ROOT),rev,timeout=60)
        m.command("git","-C",str(path),"cat-file","-e",rev+"^{commit}")
        p.require(not m.git(path,"diff","--name-only",OLD,rev,"--","deploy/c008","deploy/c008-remote","deploy/fetch","deploy/searxng"),"unit_or_base_change")

def restart_workers(c,desired,known,fixed_hash):
    p.idle(c)
    p.require(fixed(c)==fixed_hash,"worker_runtime_drift")
    validate_known(read_workers(c),*known)
    v=c.c4cfg.validate(c.read_json(c.c4rt.STATE/"runtime.json")["config"])
    p.system("stop",c.C004_SERVICE,timeout=200)
    p.require(not os.path.lexists(c.c4rt.OWNER),"profile_cleanup_incomplete")
    c.c4rt.clean_start(v)
    for role,path in worker_paths(c).items():
        p.atomic(path,desired[role])
    p.require(read_workers(c)==desired and fixed(c)==fixed_hash,"worker_settings_write")
    p.system("start",c.C004_SERVICE,timeout=760)
    c.c004_state()

def switch_gateway(c,path,rev,before,seal,label,inv):
    validate_known(product.read_files(c),*known_gateway(path,before,rev if label=="candidate" else path_revision(path)))
    data=rebind(before,rev,seal)
    p.atomic(path/(label+".json"),p.canonical({"revision":rev,"seal":seal}),mode=0o600,uid=0,gid=0)
    p.checkout(p.LOCAL,rev)
    p.checkout(p.REMOTE,rev)
    p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
    product.import_remote()
    product.asset_access()
    for k in ("local_config","local_manifest","remote_manifest"):
        p.atomic(product.paths(c)[k],data[k])
    p.require(product.read_files(c)==data and product.invariants(c)==inv,"installed_state_drift")
    return data

def path_revision(path):
    return json.loads(remote.inspect.read(path/"metadata.json",65536))["new"]

def provider_probe(role,category,result):
    hits=result.get("results",[])
    status=result.get("status")
    allowed=set(POOLS[category])
    shape=(result.get("profile")==role and result.get("category")==category and isinstance(hits,list) and len(hits)<=3
           and all(isinstance(x,dict) and x.get("profile")==role and isinstance(x.get("engines"),list) and bool(x["engines"]) and set(x["engines"])<=allowed
                   and isinstance(x.get("url"),str)
                   and (category!="image" or isinstance(x.get("image_url"),str))
                   and (category!="video" or x.get("result_kind")=="indexed_video" and x.get("playback_verified") is False) for x in hits))
    return {"status":status,"results":len(hits) if isinstance(hits,list) else 0,
            "profile":result.get("profile"),"error":result.get("error"),
            "engines_returned":result.get("engines_returned",[]),"engine_failures":result.get("engine_failures",[]),
            "contract_observed":shape,"content_observed":shape and bool(hits) and status in ("ok","partial")}

def live(c,values,report):
    # Exactly one ordinary public query per new category and profile.
    # Upstream availability is measured, not confused with worker startup.
    for role in PROFILES:
        user="worker_probe_"+secrets.token_hex(8)
        fn=(lambda r:local.client(local.MODEL,"execute",r,user)) if role=="private" else (lambda r:quality.tls_model(values,user,r))
        for category,query in (("image","mountain landscape"),("video","FreeBSD installation tutorial"),("packages","ripgrep")):
            start=time.monotonic()
            r=fn({"operation":"search","profile":role,"category":category,"query":query,"language":"en","max_results":3})
            probe=provider_probe(role,category,r)
            probe["elapsed_ms"]=round((time.monotonic()-start)*1000)
            report["probes"][role+"_"+category]=probe
            # A normalized, empty result with provider errors is still
            # evidence of the selected pool. A scope/transport failure is not.
            report["checks"][role+"_"+category+"_contract"]=probe["contract_observed"]
    product.static_gate(values,report)
    report["checks"]["local_service_isolation"]=local.service_check(local.load_install(report["revision"])[0])
    report["checks"]["no_guard_fault"]=not c.guard_exists() and not os.path.lexists(p.FAULT)
    p.require(all(report["checks"].values()),"profile_worker_acceptance")

def restore(c,rev,path,values,old_c003,inv,before,receipt,report):
    meta,original,candidate=load(path,rev,before,receipt,inv,c)
    for checkout in (p.LOCAL,p.REMOTE):
        pin=m.git(checkout,"rev-parse","HEAD")
        p.require(pin in (OLD,rev),"unrelated_revision")
        p.clean_repo(checkout,pin)
    validate_known(product.read_files(c),*known_gateway(path,before,rev))
    product.freeze(c)
    with c.lock():
        restart_workers(c,original,(original,candidate),meta["fixed"])
        seal=validate_runtime(c,original,meta["fixed"],meta["network"],report.setdefault("rollback_runtime",{}))
        restored=switch_gateway(c,path,OLD,before,seal,"restored",inv)
    local.load_install(OLD)
    remote.load_install(OLD,old_c003,restored["ingress"])
    m.verified_c005(C005_NEW)
    product.resume(c)
    fetch.installed(c,OLD,C005_NEW,values,old_c003,restored,receipt,inv)
    report["rollback_checks"]={"settings_restored":True,"network_preserved":True,"fresh_seal":True}

def run(action,rev,report):
    stage="preflight"
    mutated=frozen=False
    c=None
    path=directory(rev)
    try:
        revisions(rev)
        # Recovery is possible after a failed supervisor startup; no
        # active-worker preflight is required to read the accepted receipts.
        c=m.open_c005()
        c.installed()
        values,old_c003,inv,before,receipt=accepted(c)
        if action=="rollback":
            stage="rollback"
            restore(c,rev,path,values,old_c003,inv,before,receipt,report)
            report["status"]="rolled_back"
            return
        c=batch.trusted_candidate(rev)
        fetch.installed(c,OLD,C005_NEW,values,old_c003,before,receipt,inv)
        original=original_workers(c)
        p.require(read_workers(c)==original,"worker_settings_drift")
        candidate=worker_candidates(original)
        with c.lock():
            fixed_hash,network_hash=fixed(c),network(c)
            p.require(seal_matches(c,quality.admission(before)),"profile_runtime_unverified")
        report["checks"]["accepted_baseline"]=True
        if action=="inspect":
            report["status"]="inspection_ready"
            return
        stage="transfer"
        transfer(rev)
        stage="backup"
        save(path,rev,before,original,candidate,receipt,inv,fixed_hash,network_hash)
        stage="freeze"
        frozen=True
        product.freeze(c)
        stage="worker_restart"
        with c.lock():
            p.require(product.read_files(c)==before and read_workers(c)==original and seal_matches(c,quality.admission(before)),"profile_runtime_unverified")
            mutated=True
            restart_workers(c,candidate,(original,),fixed_hash)
            stage="network_review"
            seal=validate_runtime(c,candidate,fixed_hash,network_hash,report)
            report["checks"]["network_preserved"]=True
            stage="gateway_rebind"
            after=switch_gateway(c,path,rev,before,seal,"candidate",inv)
        stage="operator_gate"
        local.load_install(rev)
        remote.load_install(rev,old_c003,after["ingress"])
        m.verified_c005(C005_NEW)
        m.operator_gate(report)
        product.resume(c)
        frozen=False
        stage="acceptance"
        live(c,values,report)
        stage="postflight"
        fetch.installed(c,rev,C005_NEW,values,old_c003,after,receipt,inv)
        p.require(fixed(c)==fixed_hash and read_workers(c)==candidate and network(c)==network_hash,"worker_runtime_drift")
        report["checks"]["seal_current"]=True
        report["status"]="profile_workers_ready" if all(x["content_observed"] for x in report["probes"].values()) else "profile_workers_ready_provider_review"
        p.atomic(path/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(status="migration_failed",failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        if mutated:
            try:
                restore(c,rev,path,values,old_c003,inv,before,receipt,report)
                report["rollback"]="restored_with_fresh_seal"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
        elif frozen and c is not None and not os.path.lexists(p.FAULT):
            try:
                product.resume(c)
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("inspect","apply","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C004ProfileWorkers","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        p.require(os.geteuid()==0,"root_required")
        fd=os.open(product.LOCK,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        with os.fdopen(fd,"rb") as lock:
            st=os.fstat(lock.fileno())
            p.require(st.st_uid==0 and stat.S_ISREG(st.st_mode) and stat.S_IMODE(st.st_mode)==0o600,"lock_invalid")
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            run(args.action,args.revision,report)
    except (Exception,KeyboardInterrupt) as exc:
        report["error_type"]=type(exc).__name__
        if isinstance(exc,(ValueError,RuntimeError)) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
    print(json.dumps(report,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("inspection_ready","rolled_back","profile_workers_ready","profile_workers_ready_provider_review") else 1

if __name__=="__main__":
    sys.exit(main())

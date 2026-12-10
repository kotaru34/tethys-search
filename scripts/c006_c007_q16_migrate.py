#!/usr/bin/env python3
"""Evidence-only Q16 transaction. Preserve C005, core, transport and ingress.
One public IQDB attachment probe; no retries, real user files or fallback.
"""
import argparse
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
from tethys_quality.extended_trial import visual_summary

OLD="e49af62e8df9dff008a1dcbd87f0a6749d2d5418"
BACKUP=Path("/var/lib/tethys-search/acceptance/C008Q16-state")
PATHS={"config":p.CONFIG,"manifest":p.MANIFEST}
PUBLIC_IMAGE="https://raw.githubusercontent.com/kitUIN/PicImageSearch/784713e546273a09aae4b247a8b6f798825efafa/demo/images/test01.jpg"

def switched(data,revision):
    cfg=json.loads(data["config"])
    manifest=json.loads(data["manifest"])
    p.require(cfg["revision"]==manifest["revision"]==OLD and manifest["config_sha256"]==p.sha(data["config"]),"old_manifest")
    new=p.canonical(cfg|{"revision":revision})
    return {"config":new,"manifest":p.canonical(manifest|{"revision":revision,"config_sha256":p.sha(new)})}

def save(c,revision):
    p.require(not os.path.lexists(BACKUP),"migration_state_exists")
    p.clean_repo(p.LOCAL,OLD)
    p.clean_repo(p.REMOTE,p.REMOTE_REV)
    m.verified_c005(m.NEW_C005)
    p.idle(c)
    local.load_install(OLD)
    data={name:p.read_regular(path) for name,path in PATHS.items()}
    meta={"old":OLD,"new":revision,"c005":m.NEW_C005,"invariants":m.invariants(c),"hashes":{k:p.sha(v) for k,v in data.items()}}
    BACKUP.mkdir(mode=0o700)
    for k,v in data.items():
        p.atomic(BACKUP/(k+".before"),v,mode=0o600,uid=0,gid=0)
    p.atomic(BACKUP/"metadata.json",p.canonical(meta),mode=0o600,uid=0,gid=0)
    return meta,data

def load(revision):
    batch.operator.trusted(BACKUP,True)
    p.require(stat.S_IMODE(BACKUP.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(p.read_regular(BACKUP/"metadata.json"))
    p.require(meta["old"]==OLD and meta["new"]==revision and meta["c005"]==m.NEW_C005,"backup_revision")
    data={k:p.read_regular(BACKUP/(k+".before")) for k in PATHS}
    p.require({k:p.sha(v) for k,v in data.items()}==meta["hashes"],"backup_file_hashes")
    return meta,data

def stable(c,meta):
    m.preserve(c,meta)
    p.clean_repo(m.C005,m.NEW_C005)

def restore(c,revision):
    meta,data=load(revision)
    target=switched(data,revision)
    current=m.git(p.LOCAL,"rev-parse","HEAD")
    p.require(current in (OLD,revision),"unrelated_revision")
    p.clean_repo(p.LOCAL,current)
    stable(c,meta)
    for k,path in PATHS.items():
        p.require(p.read_regular(path) in (data[k],target[k]),"manifest_drift")
    p.pause(c)
    with c.lock():
        stable(c,meta)
        p.checkout(p.LOCAL,OLD)
        for k,path in PATHS.items():
            p.atomic(path,data[k])
        p.require(all(p.import_check(p.LOCAL).values()),"rollback_import_failed")
    local.load_install(OLD)
    m.operator_gate({})
    p.resume()
    stable(c,meta)
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"private","query":"fixture"},"rollback_"+secrets.token_hex(6))
    p.require(r.get("status")=="blocked","rollback_gateway")

def acceptance(image,report):
    user="q16_"+secrets.token_hex(8)
    def model(row,chat="fixture"):
        return local.client(local.MODEL,"execute",row,user,chat)
    def consent(action,row):
        return local.client(local.CONSENT,action,row,user)
    checks=report["checks"]
    probes=report["probes"]
    a=consent("attachment_add",{"profile":"standard","mime":image["mime"],"data_b64":image["data_b64"]})
    p.require(a.get("status")=="ok","artwork_fixture_attachment")
    aid=a["attachment_id"]
    try:
        g={"profile":"standard","attachment_id":aid,"mode":"visual_similarity","providers":["iqdb"]}
        checks["iqdb_model_cannot_grant"]=local.client(local.MODEL,"attachment_grant",g,user)["status"]=="blocked"
        checks["iqdb_product_denied"]=consent("attachment_grant",g|{"mode":"product"})["status"]=="unsupported"
        checks["iqdb_mixed_denied"]=consent("attachment_grant",g|{"providers":["iqdb","yandex_cbir"]})["status"]=="unsupported"
        grant=consent("attachment_grant",g)
        p.require(grant.get("status")=="ok","iqdb_grant_failed")
        row=g|{"operation":"reverse_image","consent_id":grant["consent_id"],"max_results":5}
        checks["iqdb_cross_chat_denied"]=model(row,"other").get("status")=="invalid_request"
        r=model(row)
        probes["iqdb"]=visual_summary(r)
        checks["iqdb_results"]=r.get("status") in ("ok","partial") and bool(r.get("matches")) and all(
            e.get("provider")=="iqdb" for item in r["matches"] for e in item.get("evidence",[]))
        checks["iqdb_identity_unverified"]=r.get("identity_verified") is False and all(x.get("identity_verified") is False for x in r.get("matches",[]))
        checks["iqdb_replay_denied"]=model(row).get("status")=="invalid_request"
    finally:
        checks["artwork_attachment_removed"]=consent("attachment_remove",{"profile":"standard","attachment_id":aid})["status"]=="ok"
    p.require(all(checks.values()) and not os.path.lexists(p.FAULT),"artwork_acceptance_failed")
    q={"operation":"quick_lookup","profile":"standard","query":"FreeBSD operating system","category":"standard","fetch_top":0,"max_results":5}
    first=model(q,"lookup")
    p.require(first.get("status") in ("ok","partial","ambiguous") and bool(first.get("evidence")),"lookup_fixture_failed")
    second=model(q,"lookup")
    checks["lookup_cache_hit"]=second.get("cache_hit") is True
    checks["lookup_cache_same_evidence"]=first.get("evidence")==second.get("evidence") and first.get("status")==second.get("status")
    checks["lookup_cache_quota_preserved"]=first["budget"]["remaining"]==second["budget"]["remaining"]
    probes["lookup_cache"]={"initial_status":first["status"],"first_ms":first.get("lookup_ms"),"cache_hit":second.get("cache_hit"),"blocked_engines":first.get("blocked_engines",[])}
    p.require(all(checks.values()),"cache_acceptance_failed")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("apply","rollback"))
    parser.add_argument("--revision",required=True)
    args=parser.parse_args()
    report={"checkpoint":"C008Q16","revision":args.revision,"status":"migration_failed","checks":{},"probes":{}}
    c=None
    paused=mutated=False
    stage="preflight"
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        m.revisions(args.revision)
        c=batch.trusted_candidate(args.revision)
        m.verified_c005(m.NEW_C005)
        p.require(not m.git(batch.ROOT,"diff","--name-only",OLD,args.revision,"--","deploy/c008","deploy/fetch","deploy/searxng"),"unrelated_deploy_change")
        if args.action=="rollback":
            restore(c,args.revision)
            report["status"]="rolled_back"
        else:
            p.clean_repo(p.LOCAL,OLD)
            p.require(not os.path.lexists(BACKUP),"migration_state_exists")
            stage="fixture"
            with c.lock():
                batch.operator.preflight()
                image=batch.operator.network({"operation":"fetch_public_image","url":PUBLIC_IMAGE})
            p.require(image.get("status")=="ok" and image.get("mime") in ("image/jpeg","image/png","image/webp"),"public_fixture_unavailable")
            stage="transfer"
            m.transfer_pins(p.LOCAL,batch.ROOT,m.NEW_C005,args.revision)
            stage="backup"
            meta,data=save(c,args.revision)
            target=switched(data,args.revision)
            stage="pause"
            paused=True
            p.pause(c)
            stage="switch"
            with c.lock():
                stable(c,meta)
                mutated=True
                p.checkout(p.LOCAL,args.revision)
                p.require(all(p.import_check(p.LOCAL).values()),"gateway_import_failed")
                for k,path in PATHS.items():
                    p.atomic(path,target[k])
            local.load_install(args.revision)
            stage="operator_gate"
            m.operator_gate(report)
            p.resume()
            paused=False
            stage="existing_acceptance"
            m.live_probe(args.revision,report)
            stage="artwork_cache_acceptance"
            acceptance(image,report)
            stable(c,meta)
            m.verified_c005(m.NEW_C005)
            report["status"]="artwork_runtime_ready_native_update_pending"
            p.atomic(BACKUP/"result.json",p.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        report["frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-4:]]
        if mutated and c is not None:
            try:
                restore(c,args.revision)
                report["rollback"]="restored"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
                if isinstance(rb,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(rb)):
                    report["rollback_error"]=str(rb)
        elif paused and not os.path.lexists(p.FAULT):
            try:
                p.idle(c)
                p.resume()
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"
    print(json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(",",":")),flush=True)
    return 0 if report["status"] in ("artwork_runtime_ready_native_update_pending","rolled_back") else 1

if __name__=="__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Coordinated C005/evidence revision transaction. No core/ingress restart.
Run only from the reviewed root-owned candidate checkout. Backup local
state before mutation; rollback restores exact accepted revisions and bytes.
Never clear a retained runtime guard or operator fault automatically.
"""
import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import signal
import stat
import subprocess as sp
import sys
import traceback

import c006_c007_q_promote as promote
import c006_c007_q_batch as batch

ROOT=Path(__file__).resolve().parents[1]
C005=Path("/opt/tethys-search")
OLD_C005="adcd6be9f94a769874615bc0720a886d76264f90"
NEW_C005="2033cf64f69c7539de44d2ae2ffe95d45263629e"
OLD_LOCAL="b1d4aed93c425d5582c7b5e1d6d4f74c58ab4193"
PREVIOUS=Path("/var/lib/tethys-search/acceptance/C008Q14-state")
BACKUP=PREVIOUS.with_name("C008Q14R-state")
RUNTIME=Path("/usr/local/lib/tethys-search-c005/src/tethys_search")
STATE=Path("/etc/tethys-search/c005")
RECEIPT=BACKUP.with_name("C005.json")
CONFIG=promote.CONFIG
MANIFEST=promote.MANIFEST
FILES={"owner":STATE/"owner.json","c005_manifest":STATE/"manifest.json",
       "receipt":RECEIPT,"gateway_config":CONFIG,"gateway_manifest":MANIFEST}
PACKAGES=("poppler-utils","tesseract-ocr","tesseract-ocr-eng",
          "tesseract-ocr-deu","tesseract-ocr-ukr","tesseract-ocr-jpn","fonts-dejavu-core")
C005_DIFF={"scripts/c005_browser_fixture.py","tests/fetch/test_q12_retrieval.py",
           ".github/workflows/c005-fetch.yml",
           *("src/tethys_search/"+x for x in ("fetch_broker.py","fetch_browser.py","fetch_cache_policy.py",
                    "fetch_extract.py","fetch_job.py","fetch_transport.py"))}
PARITY=("src/tethys_search","deploy/fetch","scripts/c005.py","scripts/c002.py",
        "scripts/c004_config.py","scripts/c004_runtime.py")

require=promote.require
sha=promote.sha
canonical=promote.canonical
atomic=promote.atomic
read=promote.read_regular

def git(path,*args):
    return batch.operator.git(path,*args)

def command(*args,timeout=60,check=True):
    p=sp.run(args,stdout=sp.PIPE,stderr=sp.PIPE,timeout=timeout)
    if check:
        require(p.returncode==0,"command_failed_"+Path(args[0]).name.replace("-","_"))
    return p

def revisions(revision):
    require(re.fullmatch(r"[a-f0-9]{40}",revision) is not None,"invalid_revision")
    require(os.geteuid()==0 and ROOT==batch.CANDIDATE,"candidate_checkout_required")
    promote.clean_repo(ROOT,revision)
    promote.source_access(ROOT)
    command("git","-C",str(ROOT),"cat-file","-e",NEW_C005+"^{commit}")
    require(set(git(ROOT,"diff","--name-only",OLD_C005,NEW_C005).splitlines())==C005_DIFF,"c005_change_scope")
    require(not git(ROOT,"diff","--name-only",NEW_C005,revision,"--",*PARITY),"c005_source_parity")

def verified_c005(expected):
    p=command("/usr/bin/python3","-B",str(C005/"scripts/c005.py"),"verify",timeout=60)
    r=json.loads(p.stdout)
    require(r.get("acceptance_revision")==expected and r.get("status")=="local_fetch_ready_external_gates_pending","c005_verification")
    return r

def open_c005():
    sys.path.insert(0,str(C005/"scripts"))
    import c005
    require(Path(c005.__file__).resolve()==C005/"scripts/c005.py","c005_module_path")
    return c005

def packages(allow):
    missing=[]
    for name in PACKAGES:
        r=command("dpkg-query","-W","-f=${db:Status-Status}",name,check=False)
        if r.returncode or r.stdout.decode().strip()!="installed":
            missing.append(name)
    if missing:
        require(allow,"ocr_packages_required")
        args=("apt-get","--no-install-recommends","--no-upgrade")
        simulation=command(*args,"-s","install",*missing,timeout=120).stdout.decode(errors="replace")
        # No unrelated upgrades or removals. Dependencies of the fixed
        # packages may be newly installed. No apt upgrade or autoremove.
        require(not any(l.startswith(("Remv ","Purg ")) or l.startswith("Inst ") and re.match(r"Inst \S+ \[",l)
                        for l in simulation.splitlines()),"ocr_apt_plan_changes_existing_packages")
        command(*args,"-y","install",*missing,timeout=600)
    require(Path("/usr/bin/pdftoppm").is_file() and Path("/usr/bin/tesseract").is_file(),"ocr_executables")
    langs=command("/usr/bin/tesseract","--list-langs",timeout=15).stdout.decode().splitlines()
    require({"eng","deu","ukr","jpn"}<=set(langs),"ocr_languages")
    return {"new_packages_requested":missing,"languages":["eng","deu","ukr","jpn"]}

def invariants(c):
    return {"settings":sha(read(c.base.STATE/"core-config/settings.yml")),
            "secret":sha(read(c.base.STATE/"secret.env")),
            "ingress":sha(read(promote.INGRESS)),
            "core":c.base.inspect_core(),"tcp":batch.listeners()}

def module_map(path):
    batch.operator.trusted(path,True)
    result={}
    for f in path.glob("*.py"):
        batch.operator.trusted(f,False)
        result[f.name]=read(f)
    require(result and len(result)<=64,"runtime_inventory")
    return result

def verify_modules(current,expected):
    require({k:sha(v) for k,v in current.items()}==expected,"runtime_module_hashes")

def backup(c,revision):
    require(not os.path.lexists(BACKUP),"migration_state_exists")
    promote.clean_repo(C005,OLD_C005)
    promote.clean_repo(promote.LOCAL,OLD_LOCAL)
    promote.clean_repo(promote.REMOTE,promote.REMOTE_REV)
    verified_c005(OLD_C005)
    promote.idle(c)
    import c006_c007_gateway_install as local
    local.load_install(OLD_LOCAL)
    data={name:read(p) for name,p in FILES.items()}
    old=module_map(RUNTIME)
    old_manifest=json.loads(data["c005_manifest"])
    verify_modules(old,old_manifest["files"])
    meta={"new_revision":revision,"c005_old":OLD_C005,"c005_new":NEW_C005,
          "local_old":OLD_LOCAL,"local_new":revision,
          "invariants":invariants(c),"files":{k:sha(v) for k,v in data.items()},
          "modules":{k:sha(v) for k,v in old.items()}}
    BACKUP.mkdir(mode=0o700)
    (BACKUP/"modules").mkdir(mode=0o700)
    for k,v in data.items():
        atomic(BACKUP/(k+".before"),v,mode=0o600,uid=0,gid=0)
    for k,v in old.items():
        atomic(BACKUP/"modules"/k,v,mode=0o600,uid=0,gid=0)
    atomic(BACKUP/"metadata.json",canonical(meta),mode=0o600,uid=0,gid=0)
    return meta,data,old

def load_backup(revision):
    batch.operator.trusted(BACKUP,True)
    require(stat.S_IMODE(BACKUP.stat().st_mode)==0o700,"backup_mode")
    meta=json.loads(read(BACKUP/"metadata.json"))
    require(meta["new_revision"]==revision and meta["c005_old"]==OLD_C005 and
            meta["c005_new"]==NEW_C005 and meta["local_old"]==OLD_LOCAL,"backup_revision")
    data={k:read(BACKUP/(k+".before")) for k in FILES}
    require({k:sha(v) for k,v in data.items()}==meta["files"],"backup_file_hashes")
    old=module_map(BACKUP/"modules")
    verify_modules(old,meta["modules"])
    return meta,data,old

def new_state(data,new,revision):
    owner=json.loads(data["owner"])
    manifest=json.loads(data["c005_manifest"])
    receipt=json.loads(data["receipt"])
    cfg=json.loads(data["gateway_config"])
    gw=json.loads(data["gateway_manifest"])
    require(owner.get("checkpoint")=="C005" and cfg["revision"]==OLD_LOCAL and gw["revision"]==OLD_LOCAL,"baseline_manifest")
    cfg=canonical(cfg|{"revision":revision})
    return {"owner":canonical(owner|{"revision":NEW_C005}),
            "c005_manifest":canonical(manifest|{"revision":NEW_C005,"files":{k:sha(v) for k,v in new.items()}}),
            "receipt":canonical(receipt|{"revision":NEW_C005,"status":"installed_smoke_pending"}),
            "gateway_config":cfg,
            "gateway_manifest":canonical(gw|{"revision":revision,"config_sha256":sha(cfg)})}

def transfer_pins(path,source,c005_revision,revision):
    # Local transfer of BOTH independent pins, not just the evidence head.
    for pin in (c005_revision,revision):
        command("git","-C",str(path),"fetch","--no-tags",str(source),pin,timeout=60)
        command("git","-C",str(path),"cat-file","-e",pin+"^{commit}")
    require(not git(path,"diff","--name-only",c005_revision,revision,"--",*PARITY),"production_c005_source_parity")

def checkout_local(path,revision):
    batch.out("git","-C",str(path),"fetch","--no-tags",str(ROOT),revision,timeout=60)
    promote.checkout(path,revision)

def replace_runtime(target,other):
    # Validate all existing files against either known revision before
    # replacement/removal. This also handles a partially completed apply.
    current=module_map(RUNTIME)
    require(set(current)<=set(target)|set(other),"unexpected_runtime_file")
    for k,v in current.items():
        require(v==target.get(k) or v==other.get(k),"runtime_drift")
    for k,v in target.items():
        atomic(RUNTIME/k,v,mode=0o644,uid=0,gid=0)
    for k in set(current)-set(target):
        (RUNTIME/k).unlink()
    verify_modules(module_map(RUNTIME),{k:sha(v) for k,v in target.items()})

def source_modules():
    return module_map(ROOT/"src/tethys_search")

def preserve(c,meta):
    require(invariants(c)==meta["invariants"],"unrelated_runtime_changed")
    promote.clean_repo(promote.REMOTE,promote.REMOTE_REV)
    promote.idle(c)

def scanned_pdf():
    from PIL import Image,ImageDraw,ImageFont
    im=Image.new("RGB",(800,300),"white")
    ImageDraw.Draw(im).text((40,90),"TETHYS DOCUMENT TEST",fill="black",
                            font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",48))
    b=io.BytesIO()
    im.save(b,format="PDF")
    return b.getvalue()

def operator_gate(report):
    # Execute the real production script under its exact path before
    # sockets are opened. No new network operation: only synthetic PDF.
    operator=promote.LOCAL/"scripts/c006_c007.py"
    code="import runpy,sys; runpy.run_path(sys.argv[1])['preflight']()"
    r=command("/usr/bin/python3","-I","-B","-c",code,str(operator),timeout=60,check=False)
    report["operator_preflight_exit"]=r.returncode
    require(r.returncode==0,"production_operator_preflight")
    row={"operation":"pdf_text","data_b64":base64.b64encode(scanned_pdf()).decode("ascii")}
    r=sp.run(["/usr/bin/python3","-I","-B",str(operator)],input=canonical(row),
             stdout=sp.PIPE,stderr=sp.PIPE,timeout=90)
    require(0<len(r.stdout)<=6*1024*1024,"production_operator_protocol")
    result=json.loads(r.stdout)
    report["operator_ocr"]={k:result[k] for k in ("status","error","error_type","ocr_status","ocr_performed","ocr_pages","ocr_pending_pages") if k in result}
    require(r.returncode==0 and result.get("status")=="ok" and result.get("ocr_performed") is True
            and any("TETHYS DOCUMENT TEST" in p.get("text","").upper() for p in result.get("pages",[])),
            "production_operator_ocr")

def live_probe(revision,report):
    import c006_c007_gateway_install as local
    cfg,_=local.load_install(revision)
    user="q14_"+secrets.token_hex(8)
    def model(row,chat="fixture"):
        return local.client(local.MODEL,"execute",row,user,chat)
    def consent(action,row):
        return local.client(local.CONSENT,action,row,user)
    checks=report.setdefault("checks",{})
    probes=report.setdefault("probes",{})
    checks["profile_denials"]=all(model({"operation":"search","profile":p,"query":"fixture"})["status"]=="blocked" for p in ("private","tor"))
    a=consent("attachment_add",{"profile":"standard","mime":"application/pdf","data_b64":base64.b64encode(scanned_pdf()).decode("ascii")})
    require(a.get("status")=="ok","ocr_fixture_attachment")
    aid=a["attachment_id"]
    try:
        r=model({"operation":"pdf","profile":"standard","attachment_id":aid})
        probes["ocr"]={k:r[k] for k in ("status","error","fault_reason","page_count","ocr_status","ocr_performed","ocr_pages","ocr_pending_pages") if k in r}
        checks["scanned_pdf_ocr"]=r.get("status")=="ok" and r.get("ocr_performed") is True and any("TETHYS DOCUMENT TEST" in p.get("text","").upper() for p in r.get("pages",[]))
    finally:
        checks["attachment_removed"]=consent("attachment_remove",{"profile":"standard","attachment_id":aid})["status"]=="ok"
    require(checks["scanned_pdf_ocr"] and checks["attachment_removed"] and not os.path.lexists(promote.FAULT),"ocr_acceptance_failed")
    q={"operation":"quick_lookup","profile":"standard","query":"FreeBSD operating system","category":"standard","fetch_top":0,"max_results":5}
    r=model(q)
    probes["lookup"]={k:r[k] for k in ("status","error","fault_reason","lookup_mode","lookup_ms","search_status","blocked_engines","budget") if k in r}|{"evidence":len(r.get("evidence",[]))}
    checks["fast_lookup"]=r.get("status") in ("ok","partial","ambiguous") and r.get("lookup_mode")=="fast_preview" and bool(r.get("evidence"))
    require(checks["fast_lookup"] and not os.path.lexists(promote.FAULT),"lookup_acceptance_failed")
    f={"operation":"fetch","profile":"standard","url":"https://docs.python.org/3/library/ipaddress.html","mode":"documentation","max_chars":1000}
    r=model(f)
    probes["fetch"]={k:r[k] for k in ("status","error","fault_reason","snapshot_chars","snapshot_truncated","cache_ttl_seconds","next_offset","continuation_unavailable") if k in r}
    checks["fetch"]=r.get("status")=="ok" and bool(r.get("markdown")) and type(r.get("snapshot_chars")) is int
    if r.get("next_offset"):
        s=model(f|{"offset":r["next_offset"]})
        checks["cached_continuation"]=s.get("cache_hit") is True and s.get("offset")==r["next_offset"] and s.get("retrieved_at")==r.get("retrieved_at")
    elif r.get("truncated"):
        checks["no_phantom_continuation"]=r.get("continuation_unavailable") is not None or r.get("snapshot_truncated") is True
    checks["service_isolation"]=local.service_check(cfg)
    checks["no_backend_fault"]=not os.path.lexists(promote.FAULT)
    require(all(checks.values()),"local_acceptance_failed")
    # Existing role-separated TLS bridge, no new auth/configuration.
    import c006_c007_remote_install as remote
    remote.ROOT=promote.REMOTE
    v=json.loads(read(promote.INGRESS.with_name("operator.json"),8192))
    credentials={role:read(promote.REMOTE_CONF/(role+".secret"),128).decode().strip() for role in ("model","consent")}
    rc,rp=remote.tls_probe((v["bind"],v["edge"],v["family"],v["ai_source"]),credentials)
    report["tls_checks"],report["tls_probes"]=rc,rp
    require(all(rc.values()) and rp["search"]["results"]>0,"tls_acceptance_failed")

def restore(c,revision):
    meta,data,old=load_backup(revision)
    new=source_modules()
    want=new_state(data,new,revision)
    for path,allowed in ((C005,(OLD_C005,NEW_C005)),(promote.LOCAL,(OLD_LOCAL,revision))):
        current=git(path,"rev-parse","HEAD")
        require(current in allowed,"unrelated_revision")
        promote.clean_repo(path,current)
    preserve(c,meta)
    for name,path in FILES.items():
        current=read(path)
        # C005 smoke updates its receipt independently. Its two permitted
        # revision values are checked rather than comparing dynamic bytes.
        if name=="receipt":
            require(json.loads(current).get("revision") in (json.loads(data[name])["revision"],NEW_C005),"receipt_drift")
        else:
            require(current in (data[name],want[name]),"manifest_drift")
    promote.pause(c)
    with c.lock():
        preserve(c,meta)
        checkout_local(C005,OLD_C005)
        checkout_local(promote.LOCAL,OLD_LOCAL)
        replace_runtime(old,new)
        for k,path in FILES.items():
            atomic(path,data[k])
        require(all(promote.import_check(promote.LOCAL).values()),"rollback_import_failed")
    verified_c005(OLD_C005)
    promote.resume()
    preserve(c,meta)
    import c006_c007_gateway_install as local
    local.load_install(OLD_LOCAL)
    r=local.client(local.MODEL,"execute",{"operation":"search","profile":"private","query":"fixture"},"rollback_"+secrets.token_hex(6))
    require(r.get("status")=="blocked","rollback_gateway")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("apply","rollback"))
    parser.add_argument("--revision",required=True)
    parser.add_argument("--install-ocr",action="store_true")
    args=parser.parse_args()
    report={"checkpoint":"C008Q14","revision":args.revision,"status":"migration_failed"}
    c=None
    paused=mutated=False
    stage="preflight"
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    try:
        os.umask(0o077)
        revisions(args.revision)
        c=open_c005()
        if args.action=="rollback":
            restore(c,args.revision)
            report["status"]="rolled_back"
        else:
            require(not os.path.lexists(BACKUP),"migration_state_exists")
            promote.clean_repo(C005,OLD_C005)
            promote.clean_repo(promote.LOCAL,OLD_LOCAL)
            verified_c005(OLD_C005)
            stage="transfer_pins"
            transfer_pins(promote.LOCAL,ROOT,NEW_C005,args.revision)
            report["production_git_objects_verified"]=True
            stage="packages"
            report["ocr_packages"]=packages(args.install_ocr)
            stage="backup"
            meta,data,old=backup(c,args.revision)
            new=source_modules()
            want=new_state(data,new,args.revision)
            stage="pause"
            paused=True
            promote.pause(c)
            stage="c005_switch"
            with c.lock():
                preserve(c,meta)
                mutated=True
                checkout_local(C005,NEW_C005)
                replace_runtime(new,old)
                for k in ("owner","c005_manifest","receipt"):
                    atomic(FILES[k],want[k])
            stage="c005_smoke"
            p=command("/usr/bin/python3","-B",str(C005/"scripts/c005.py"),"retry",timeout=1800,check=False)
            report["c005_smoke_exit"]=p.returncode
            require(p.returncode==0,"c005_smoke_failed")
            verified_c005(NEW_C005)
            stage="gateway_switch"
            with c.lock():
                preserve(c,meta)
                checkout_local(promote.LOCAL,args.revision)
                require(all(promote.import_check(promote.LOCAL).values()),"gateway_import_failed")
                for k in ("gateway_config","gateway_manifest"):
                    atomic(FILES[k],want[k])
            stage="operator_gate"
            operator_gate(report)
            promote.resume()
            paused=False
            stage="live_acceptance"
            live_probe(args.revision,report)
            preserve(c,meta)
            verified_c005(NEW_C005)
            report["status"]="retrieval_runtime_ready_native_update_pending"
            atomic(BACKUP/"result.json",canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(exc)):
            report["error"]=str(exc)
        report["error_frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-4:]]
        if mutated and c is not None:
            try:
                restore(c,args.revision)
                report["rollback"]="restored"
            except Exception as rb:
                report["rollback"]="review_required"
                report["rollback_error_type"]=type(rb).__name__
                if isinstance(rb,RuntimeError) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}",str(rb)):
                    report["rollback_error"]=str(rb)
                report["rollback_frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(rb.__traceback__)[-4:]]
        elif paused:
            try:
                promote.resume()
                report["rollback"]="no_mutation_sockets_resumed"
            except Exception:
                report["rollback"]="review_required"
    print(json.dumps(report,ensure_ascii=False,sort_keys=True),flush=True)
    return 0 if report["status"] in ("retrieval_runtime_ready_native_update_pending","rolled_back") else 1

if __name__=="__main__":
    sys.exit(main())

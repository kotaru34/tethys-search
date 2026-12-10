#!/usr/bin/env python3
"""Emergency operator-approved Q14 rollback, run via pinned git show.
Do not check out this file over the original migration candidate.
No network probes until the previous accepted runtime is restored.
"""
import json
import os
from pathlib import Path
import stat
import subprocess as sp
import sys
import traceback

ROOT=Path("/opt/tethys-search-q")
REV="91ac5830f71ec6d626759b8d187456ab88d2d6c3"
sys.path.insert(0,str(ROOT/"scripts"))
import c006_c007_q14_migrate as m
p=m.promote
MARKER=p.FAULT
ARCHIVE=m.BACKUP/"backend-fault.before-recovery"
PREFIXES=("tethys-c005-broker-","tethys-c005-job-","tethys-c006-offline-","tethys-c006-upload-")
NEEDLES=(b"/scripts/c006_c007.py",b"tethys_evidence.worker",b"tethys_evidence.upload",
         b"tethys_search.fetch_job",b"tethys_search.fetch_broker")

def require(ok,code):
    if not ok:
        raise RuntimeError(code)

def run(*args,timeout=45):
    return sp.run(args,stdout=sp.PIPE,stderr=sp.DEVNULL,timeout=timeout)

def no_workers(c):
    require(not c.guard_exists(),"guard_still_present")
    for a in c.account_state().values():
        require(not c.account_processes(a["uid"]),"fetch_uid_busy")
    r=run("systemctl","list-units","--all","--type=service","--no-legend","--plain","--no-pager")
    require(r.returncode==0,"unit_inventory_failed")
    for line in r.stdout.decode().splitlines():
        fields=line.split()
        if fields and fields[0].startswith(PREFIXES):
            require(len(fields)>=4 and fields[2] in ("inactive","failed"),"transient_worker_busy")
            x=run("systemctl","show",fields[0],"-p","MainPID","--value")
            require(x.returncode==0 and x.stdout.strip()==b"0","transient_worker_pid")
    for d in Path("/proc").iterdir():
        if not d.name.isdigit() or int(d.name)==os.getpid():
            continue
        try:
            argv=(d/"cmdline").read_bytes().split(b"\0")
        except (FileNotFoundError,ProcessLookupError):
            continue
        if not argv:
            continue
        # Compare actual arguments, never log commands or payloads.
        for arg in argv:
            if arg.endswith(NEEDLES[0]) or arg in NEEDLES[1:]:
                raise RuntimeError("operator_or_worker_busy")

def diagnose():
    r=run("git","-C",str(p.LOCAL),"cat-file","-e",m.NEW_C005+"^{commit}")
    found=r.returncode==0
    return {"c005_object_in_evidence":found,
            "suspected_cause":"missing_c005_commit_object" if not found else "not_established"}

def main():
    report={"checkpoint":"C008Q14-recovery","status":"recovery_review_required"}
    stage="preflight"
    archived=False
    try:
        os.umask(0o077)
        m.revisions(REV)
        c=m.open_c005()
        meta,data,old=m.load_backup(REV)
        require(m.invariants(c)==meta["invariants"],"unrelated_runtime_changed")
        p.clean_repo(p.REMOTE,p.REMOTE_REV)
        for path,allowed in ((m.C005,(m.OLD_C005,m.NEW_C005)),(p.LOCAL,(m.OLD_LOCAL,REV))):
            current=m.git(path,"rev-parse","HEAD")
            require(current in allowed,"unrelated_revision")
            p.clean_repo(path,current)
        report["diagnosis"]=diagnose()
        st=MARKER.lstat()
        require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and not st.st_mode&0o022 and st.st_size<256,"unexpected_fault_marker")
        marker=MARKER.read_bytes()
        require(marker==b"operator_inflight_or_review_required\n","unknown_fault_marker")
        require(not os.path.lexists(ARCHIVE),"recovery_archive_exists")
        # Validate all rollback state before touching sockets.
        new=m.source_modules()
        want=m.new_state(data,new,REV)
        current=m.module_map(m.RUNTIME)
        require(set(current)<=set(old)|set(new),"unexpected_runtime_file")
        require(all(v==old.get(k) or v==new.get(k) for k,v in current.items()),"runtime_drift")
        for name,path in m.FILES.items():
            raw=m.read(path)
            if name=="receipt":
                require(json.loads(raw).get("revision") in (json.loads(data[name])["revision"],m.NEW_C005),"receipt_drift")
            else:
                require(raw in (data[name],want[name]),"manifest_drift")
        stage="quiesce"
        # Stop acceptance of new requests, not SearXNG, ingress or C004.
        p.system("stop",p.GATEWAY+".socket",p.BACKEND+".socket")
        with c.lock():
            no_workers(c)
            p.system("stop",p.GATEWAY+".service",p.BACKEND+".service")
            no_workers(c)
            require(m.invariants(c)==meta["invariants"],"unrelated_runtime_changed")
            require(MARKER.read_bytes()==marker,"fault_marker_changed")
            # Archive the exact marker BEFORE allowing the existing rollback
            # to pass its idle gate. No blind rm; keep the evidence.
            m.atomic(ARCHIVE,marker,mode=0o600,uid=0,gid=0)
            MARKER.unlink()
            archived=True
        stage="restore"
        m.restore(c,REV)
        report.update(status="rolled_back",fault_archived=True,
                      c005_revision=m.git(m.C005,"rev-parse","HEAD"),
                      evidence_revision=m.git(p.LOCAL,"rev-parse","HEAD"))
        m.atomic(m.BACKUP/"recovery.json",m.canonical(report),mode=0o600,uid=0,gid=0)
    except (Exception,KeyboardInterrupt) as exc:
        report.update(failed_stage=stage,error_type=type(exc).__name__)
        if isinstance(exc,RuntimeError) and str(exc).replace("_","").isalnum() and len(str(exc))<90:
            report["error"]=str(exc)
        report["frames"]=[{"file":Path(f.filename).name,"function":f.name,"line":f.lineno} for f in traceback.extract_tb(exc.__traceback__)[-4:]]
        if archived and not os.path.lexists(MARKER):
            try:
                # Restore fail-closed behavior if rollback cannot be verified.
                m.atomic(MARKER,ARCHIVE.read_bytes(),mode=0o600,uid=0,gid=0)
                report["fault_relatched"]=True
            except OSError:
                report["fault_relatched"]=False
        report["fault_archived"]=archived
    print(json.dumps(report,sort_keys=True),flush=True)
    return 0 if report["status"]=="rolled_back" else 1

if __name__=="__main__":
    sys.exit(main())

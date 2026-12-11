#!/usr/bin/env python3
"""CI-only real service lifecycle. Never run on the Tethys VM.
The privileged operator and C005 check are replaced by explicit fixtures;
no live fetch, provider or original C005 acceptance claim.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys

import c006_c007_gateway_install as install

SOURCE=Path(__file__).resolve().parents[1]
FAKE_OPERATOR="""import base64,json,sys
row=json.load(sys.stdin)
op=row.get("operation")
if op=="pdf_text":
    result={"status":"ok","page_count":1,"pages":[{"page":1,"text":"fixture"}]}
elif op=="search_live":
    result={"status":"ok","profile":"standard","results":[{"title":"fixture","url":"https://example.com/"}]}
elif op=="quick_lookup_live":
    result={"status":"ok","profile":"standard","evidence":[{"title":"fixture","url":"https://example.com/","excerpt":"fixture"}],"structured_sources":1}
elif op=="visual_search":
    result={"status":"ok","profile":"standard","mode":row["mode"],"matches":[{"source_url":"https://example.org/fixture-source","title":"Synthetic fixture"}],"providers":[{"provider":"yandex_cbir","status":"ok"}]}
elif op=="thumbnail_live":
    data=b"\\xff\\xd8synthetic fixture\\xff\\xd9"
    result={"status":"ok","mime":"image/jpeg","data_b64":base64.b64encode(data).decode(),"bytes":len(data),"cache_ttl_seconds":20}
elif op=="fetch_live":
    result={"status":"ok","profile":"standard","markdown":"fixture"}
else:
    result={"status":"unavailable","error":"unexpected_fixture_operation"}
print(json.dumps(result))
"""

def main(before_rollback=None):
    if os.geteuid()!=0 or os.environ.get("GITHUB_ACTIONS")!="true":
        raise RuntimeError("disposable CI runner only")
    for p in (install.ROOT,install.CONF,install.SOCKET_DIR,install.FAULT):
        if os.path.lexists(p):
            raise RuntimeError("fixture path collision")
    # Exact fixed runtime paths in a disposable runner, never a production
    # mock switch in the service or operator.
    os.umask(0o022) # test checkout must satisfy the same strict ownership/mode gates
    root=install.ROOT
    root.mkdir(mode=0o755)
    shutil.copytree(SOURCE/"src",root/"src",ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    shutil.copytree(SOURCE/"deploy/c008",root/"deploy/c008")
    (root/"scripts").mkdir()
    (root/"scripts/c006_c007.py").write_text(FAKE_OPERATOR)
    def git(*args):
        return sp.check_output(["/usr/bin/git","-C",str(root),*args],stderr=sp.PIPE,text=True).strip()
    git("init","-q")
    git("add",".")
    git("-c","user.name=CI fixture","-c","user.email=fixture@example.invalid","commit","-qm","fixture")
    rev=git("rev-parse","HEAD")
    # Hosted runner Git defaults may create a shared/group-writable .git.
    # This is our newly created disposable repository, never a guest checkout.
    for p in (root,root/".git",root/"scripts",root/"scripts/c006_c007.py"):
        st=p.lstat()
        if st.st_uid!=0 or p.is_symlink():
            raise RuntimeError("fixture_ownership")
        p.chmod(0o755 if p.is_dir() else 0o644)
    sys.path.insert(0,str(root/"src"))
    from tethys_evidence.gateway_backend import OperatorBackend
    OperatorBackend(rev).check_revision()
    install.verify_c005=lambda:True
    original_probe=install.probe
    def diagnostic_probe(cfg):
        checks,probes=original_probe(cfg)
        if not all(checks.values()):
            # This runner contains only generated public fake-operator data.
            print(json.dumps({"checks":checks,"probes":probes}),flush=True)
            log=sp.run(["journalctl","--no-pager","-n","40","-u",install.GATEWAY+".service","-u",install.BACKEND+".service"],capture_output=True,text=True)
            print(log.stdout,flush=True)
        return checks,probes
    install.probe=diagnostic_probe
    try:
        report=install.apply(rev)
    except install.AcceptanceError as exc:
        print(json.dumps({"status":"failed","checks":exc.checks,"probes":exc.probes},sort_keys=True),flush=True)
        raise
    assert report["status"]=="local_services_ready_remote_ingress_pending"
    assert all(report["checks"].values())
    cfg,manifest=install.load_install(rev)
    assert cfg["revision"]==rev
    assert all(install.prop(name,"UnitFileState")=="enabled" for name in install.SOCKETS)
    # Real installed Unix broker with a synthetic operator. The existing
    # gateway identity may call the internal thumbnail operation; the
    # normal model and consent APIs must not expose it.
    row={"operation":"thumbnail_live","profile":"standard","url":"https://example.org/fixture.png"}
    code=("import sys,json; sys.path.insert(0,sys.argv[1]); "
          "from tethys_evidence.gateway_wire import exchange; "
          "print(json.dumps(exchange('/run/tethys-c008/backend.sock',json.load(sys.stdin),expected_uid=0,wait=10)))")
    proc=sp.run(["/usr/sbin/runuser","-u","tethys-c008-gateway","--","/usr/bin/python3","-I","-B","-c",code,str(root/"src")],
                input=json.dumps(row).encode(),capture_output=True,timeout=20)
    assert proc.returncode==0
    reply=json.loads(proc.stdout)
    assert reply["status"]=="ok" and reply["mime"]=="image/jpeg" and reply["cache_ttl_seconds"]==20
    assert install.client(install.MODEL,"execute",row,"thumbnail_fixture")["status"]=="invalid_request"
    assert install.client(install.CONSENT,"thumbnail_live",row,"thumbnail_fixture")["status"]=="blocked"
    assert not os.path.lexists(install.FAULT)
    print(json.dumps({"thumbnail_broker":{"internal_gateway_peer":True,"model_denied":True,"consent_denied":True,"no_fault":True},
                      "scope":"actual installed systemd socket broker; synthetic operator reply"}),flush=True)
    if before_rollback is not None:
        before_rollback()
    install.stop_local()
    for name in install.UNITS:
        (install.UNIT_DIR/name).unlink()
    install.MANIFEST.unlink()
    install.CONFIG.unlink()
    install.CONF.rmdir()
    install.system("daemon-reload")
    assert not (install.SOCKET_DIR/"gateway.sock").exists()
    assert not (install.SOCKET_DIR/"backend.sock").exists()
    print(json.dumps({"status":"passed","checks":report["checks"],"rollback":True,
                      "scope":"real systemd services and accounts, fake operator/C005; disposable CI only"}))

if __name__=="__main__":
    main()

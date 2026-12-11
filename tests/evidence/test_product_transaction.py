"""Exercise the actual product transaction with temporary files and fake
host process/systemd interfaces. No network, root requirement or VM mutation.
The real systemd/TLS and pinned container fixtures test those boundaries
independently.
"""
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c003_config
import c006_c007_product_migrate as op
from tethys_quality.policy import extended_production_settings
from tethys_quality.product_migration import transition,OLD_EVIDENCE,OLD_TRANSPORT,C005
from tethys_remote.ingress import extend_config
from tethys_evidence.gateway_local import LocalGateway

REV="a"*40
VALUES=("10.0.0.10","10.0.0.11","family.example.org","10.0.0.12")
CORE="synthetic-core-identity"

class Host:
    def __init__(self,tmp,stack,*,failure=None):
        self.stack=stack
        self.root=Path(tmp)
        self.failure=failure
        self.running=True
        self.extra_listener=False
        self.events=[]
        self.lock_held=False
        self.locked_verifications=0
        self.acceptance=self.root/"acceptance"
        self.acceptance.mkdir()
        state=self.root/"standard"
        (state/"core-config").mkdir(parents=True)
        self.settings=state/"core-config/settings.yml"
        self.secret=state/"secret.env"
        self.secret.write_bytes(b"synthetic fixture")
        self.paths={"settings":self.settings,"local_config":self.root/"local.json",
                    "local_manifest":self.root/"local-installed.json","ingress":self.root/"nginx.conf",
                    "remote_manifest":self.root/"remote-installed.json"}
        self.c003=c003_config.nginx_config(*VALUES).encode()
        self.ingress=extend_config(self.c003.decode(),self.c003.decode(),VALUES[0]).encode()
        local=op.p.canonical({"revision":OLD_EVIDENCE,"gateway_uid":1,"model_uid":2,"consent_uid":3})
        self.before={"settings":op.p.canonical(extended_production_settings(["sepiasearch"])),
                     "local_config":local,"local_manifest":op.p.canonical({"revision":OLD_EVIDENCE,"config_sha256":op.p.sha(local),"units":{"fixture":"hash"}}),
                     "ingress":self.ingress,"remote_manifest":op.p.canonical({"revision":OLD_TRANSPORT,"baseline":op.p.sha(self.c003),"candidate":op.p.sha(self.ingress),"units":{"fixture":"hash"},"hashes":{"fixture":"hash"},"mode":384,"gid":0})}
        self.after=transition(self.before,REV,self.c003,VALUES[2],VALUES[0])
        for k,path in self.paths.items():
            path.write_bytes(self.before[k])
            path.chmod(0o600)
        receipt=self.acceptance/"Q20.json"
        receipt.write_bytes(op.p.canonical({"revision":OLD_EVIDENCE,"status":"lookup_runtime_ready_native_update_pending","checks":{"local":True},"tls_checks":{"tls":True}}))
        self.heads={op.p.LOCAL:OLD_EVIDENCE,op.p.REMOTE:OLD_TRANSPORT,op.m.C005:C005}
        self.c=SimpleNamespace(base=SimpleNamespace(STATE=state,inspect_core=self.inspect_core,compose=self.compose),
                               lock=self.lock,guard_exists=lambda:False,
                               verify=self.verify_locked,__file__=str(op.m.C005/"scripts/c005.py"),
                               installed=lambda:{"revision":C005},RECEIPT="fixture",
                               read_json=lambda path:{"revision":C005,"acceptance_revision":C005,"status":"local_fetch_ready_external_gates_pending"},
                               PROFILES=("standard","private","tor"),unit_names=lambda role:(role,),unit_active=lambda unit:False)
        self.gateway=LocalGateway(lambda row:{"status":"unavailable","error":"unexpected_backend"})
        atomic=op.p.atomic
        def atomic_fixture(path,data,**kw):
            # Real atomic file writer, only substitute current fixture UID/GID.
            return atomic(path,data,mode=kw.get("mode"),uid=os.geteuid(),gid=os.getegid())
        def trusted(path,directory):
            if path.is_symlink() or not (path.is_dir() if directory else path.is_file()):
                raise RuntimeError("fixture_state")
        self.patch(op,"STATE",self.acceptance)
        self.patch(op,"Q20",receipt)
        self.patch(op.p,"CONFIG",self.paths["local_config"])
        self.patch(op.p,"MANIFEST",self.paths["local_manifest"])
        self.patch(op.p,"INGRESS",self.paths["ingress"])
        self.patch(op.p,"FAULT",self.root/"fault")
        self.patch(op.remote,"NGINX",self.paths["ingress"])
        self.patch(op.remote,"MANIFEST",self.paths["remote_manifest"])
        self.patch(op.p,"atomic",atomic_fixture)
        self.patch(op.batch.operator,"trusted",trusted)
        self.patch(op.remote.inspect,"read",op.p.read_regular)
        self.patch(op.m,"revisions",lambda revision:None)
        self.patch(op.m,"verified_c005",self.verify_external)
        self.patch(op.batch,"trusted_candidate",self.trusted_candidate)
        self.patch(op.m,"open_c005",lambda:self.c)
        self.patch(op.m,"git",self.git)
        self.patch(op.m,"command",lambda *a,**kw:SimpleNamespace(returncode=0,stdout=b""))
        self.patch(op.p,"clean_repo",self.clean_repo)
        self.patch(op.p,"checkout",self.checkout)
        self.patch(op.p,"import_check",lambda path:{"fixture":True})
        self.patch(op.p,"idle",lambda c:None)
        self.patch(op.p,"pause",lambda c:self.events.append("local_paused"))
        self.patch(op.p,"resume",lambda:self.events.append("local_resumed"))
        self.patch(op.p,"system",lambda *a:self.events.append(tuple(a)))
        self.patch(op.p,"restart_core",self.restart_core)
        self.patch(op.batch,"listeners",self.listeners)
        self.patch(op.batch,"baseline_request",self.core_request)
        self.patch(op.remote,"baseline",lambda:(VALUES,self.c003,self.ingress))
        self.patch(op.remote,"firewall_snapshot",lambda:b"fixture firewall")
        self.patch(op.remote,"load_install",self.remote_install)
        self.patch(op.remote,"prop",lambda unit,key:"active" if key=="ActiveState" else "enabled")
        self.patch(op.remote,"reload_nginx",lambda:self.events.append("nginx_reload"))
        self.patch(op.remote,"services_ok",lambda:True)
        self.patch(op.local,"load_install",self.local_install)
        self.patch(op.local,"client",self.client)
        self.patch(op,"transfer",lambda revision:self.events.append("transfer"))
        self.patch(op,"import_remote",lambda:None)
        self.patch(op,"asset_access",lambda:None)
        self.patch(op,"cse_before",lambda:{"checkpoint":"C003-cse-diagnostics","status":"local_diagnostics_ready"})
        self.patch(op,"static_gate",self.static_gate)
        self.patch(op.m,"operator_gate",lambda report:report.update(operator_preflight_exit=0))
        self.patch(op.m,"live_probe",lambda revision,report:report["checks"].update(existing_acceptance=True))
    def trusted_candidate(self,revision):
        self.inspect_core()
        return self.c
    @contextlib.contextmanager
    def lock(self):
        if self.lock_held:
            raise RuntimeError("fixture_nested_operator_lock")
        self.lock_held=True
        try:
            yield
        finally:
            self.lock_held=False
    def verify_locked(self):
        if not self.lock_held:
            raise RuntimeError("fixture_lock_required")
        self.locked_verifications+=1
        print(json.dumps({"acceptance_revision":C005,"status":"local_fetch_ready_external_gates_pending"}))
        return 0
    def verify_external(self,revision):
        if self.lock_held:
            raise RuntimeError("fixture_nested_operator_lock")
        if revision!=C005:
            raise RuntimeError("fixture_c005_revision")
    def patch(self,obj,name,value):
        self.stack.enter_context(patch.object(obj,name,value))
    def git(self,path,*args):
        return self.heads[path] if args==("rev-parse","HEAD") else ""
    def clean_repo(self,path,revision):
        if self.heads[path]!=revision:
            raise RuntimeError("installed_revision")
    def checkout(self,path,revision):
        self.heads[path]=revision
        self.events.append(("checkout",path,revision))
    def inspect_core(self):
        if not self.running:
            raise RuntimeError("core_not_running")
        return CORE
    def compose(self,*args,**kw):
        if args!=("ps","-a","-q","core"):
            raise AssertionError(args)
        return CORE
    def listeners(self):
        return sorted(["127.0.0.1:8080"]*int(self.running)+["127.0.0.1:18443","127.0.0.1:18444"]+["127.0.0.1:9000"]*int(self.extra_listener))
    def restart_core(self,c):
        self.events.append("core_restart")
        if self.failure and self.settings.read_bytes()==self.after["settings"]:
            self.running=False
            self.extra_listener=self.failure=="unrelated_listener"
            raise RuntimeError("synthetic_core_boot_failed")
        self.running=True
    def core_request(self,path,**kw):
        self.inspect_core()
        cfg=json.loads(self.settings.read_bytes())
        if path=="/":
            footer=b'<a href="/reverse-image">Visual</a>' if "brand" in cfg else b""
            return 200,"text/html",b"Tethys Search"+footer
        rows=[{"name":r["name"],"enabled":not r.get("disabled",False),"categories":r.get("categories",[])} for r in cfg["engines"]]
        return 200,"application/json",json.dumps({"engines":rows}).encode()
    def local_install(self,revision):
        config=json.loads(self.paths["local_config"].read_bytes())
        manifest=json.loads(self.paths["local_manifest"].read_bytes())
        if config["revision"]!=revision or manifest["revision"]!=revision or manifest["config_sha256"]!=op.p.sha(self.paths["local_config"].read_bytes()):
            raise RuntimeError("local_manifest")
        return config,manifest
    def remote_install(self,revision,baseline,ingress):
        manifest=json.loads(self.paths["remote_manifest"].read_bytes())
        if manifest["revision"]!=revision or manifest["baseline"]!=op.p.sha(baseline) or manifest["candidate"]!=op.p.sha(ingress) or self.paths["ingress"].read_bytes()!=ingress:
            raise RuntimeError("remote_manifest")
        return manifest
    def client(self,name,action,row,user,chat="fixture"):
        role="model" if name==op.local.MODEL else "consent"
        return self.gateway.handle(role,{"action":action,"user":user,"chat":chat,"request":row})
    def static_gate(self,values,report,*,old=False):
        if self.paths["ingress"].read_bytes()!=(self.before if old else self.after)["ingress"]:
            raise RuntimeError("fixture_ingress")
        report["checks"]["family_ingress"]=True
    def run(self,action):
        report={"checkpoint":"C008Product","revision":REV,"status":"migration_failed","checks":{},"probes":{}}
        op.run(action,REV,report)
        return report
    def current(self):
        return {k:path.read_bytes() for k,path in self.paths.items()}

class ProductTransactionTests(unittest.TestCase):
    def test_apply_verify_and_explicit_rollback(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            host=Host(tmp,stack)
            before=host.current()
            report=host.run("apply")
            self.assertEqual(report["status"],"product_runtime_ready_native_and_browser_review_pending",report)
            self.assertEqual(host.current(),host.after)
            self.assertEqual(host.locked_verifications,1)
            self.assertTrue(all(report["checks"].values()))
            directory=op.state_dir(REV)
            self.assertTrue((directory/"result.json").is_file())
            self.assertEqual(host.run("verify")["status"],"verified")
            self.assertEqual(host.run("rollback")["status"],"rolled_back")
            self.assertEqual(host.current(),before)
            self.assertEqual(host.heads[op.p.LOCAL],OLD_EVIDENCE)
            self.assertEqual(host.heads[op.p.REMOTE],OLD_TRANSPORT)
            self.assertEqual(host.heads[op.m.C005],C005)
            self.assertEqual(host.secret.read_bytes(),b"synthetic fixture")

    def test_failed_new_core_restores_exact_old_bytes(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            host=Host(tmp,stack,failure="core")
            report=host.run("apply")
            self.assertEqual(report["status"],"migration_failed")
            self.assertEqual(report["rollback"],"restored",report)
            self.assertEqual(host.current(),host.before)
            self.assertTrue(host.running)
            self.assertTrue(report["failure_receipt_written"])
            failure=json.loads((op.state_dir(REV)/"failure.json").read_bytes())
            self.assertEqual(failure["failed_stage"],"switch")
            self.assertEqual(failure["rollback"],"restored")
            self.assertFalse((op.state_dir(REV)/"result.json").exists())

    def test_unrelated_listener_drift_requires_review_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            host=Host(tmp,stack,failure="unrelated_listener")
            report=host.run("apply")
            self.assertEqual(report["rollback"],"review_required",report)
            self.assertEqual(report["rollback_error"],"rollback_listener_drift")
            self.assertEqual(host.current(),host.after)
            self.assertTrue(report["failure_receipt_written"])

    def test_explicit_recovery_after_interruption_with_stopped_core(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            host=Host(tmp,stack)
            inv=op.invariants(host.c)
            directory=op.state_dir(REV)
            op.save(directory,REV,host.before,host.after,inv,{"status":"fixture"})
            for k,path in host.paths.items():
                path.write_bytes(host.after[k])
            host.heads[op.p.LOCAL]=REV
            host.heads[op.p.REMOTE]=REV
            host.running=False
            result=host.run("rollback")
            self.assertEqual(result["status"],"rolled_back",result)
            self.assertTrue(host.running)
            self.assertEqual(host.current(),host.before)
            self.assertEqual(host.locked_verifications,1)

    def test_recovery_refuses_active_c005_worker(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            host=Host(tmp,stack)
            host.c.unit_active=lambda unit:True
            report=host.run("rollback")
            self.assertEqual(report["error"],"c005_stale_runtime")
            self.assertEqual(host.current(),host.before)
            self.assertEqual(host.events,[])

    def test_verify_requires_enabled_socket_inventory(self):
        with tempfile.TemporaryDirectory() as tmp,contextlib.ExitStack() as stack:
            host=Host(tmp,stack)
            self.assertEqual(host.run("apply")["status"],"product_runtime_ready_native_and_browser_review_pending")
            host.patch(op.remote,"prop",lambda unit,key:"active" if key=="ActiveState" else "disabled")
            report=host.run("verify")
            self.assertEqual(report["status"],"migration_failed")
            self.assertEqual(report["error"],"socket_inventory")

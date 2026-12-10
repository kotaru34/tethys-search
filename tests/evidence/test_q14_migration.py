import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_q14_migrate as m

class MigrationTests(unittest.TestCase):
    def test_exact_manifest_repin(self):
        old={"owner":m.canonical({"checkpoint":"C005","revision":m.OLD_C005}),
             "c005_manifest":m.canonical({"revision":m.OLD_C005,"files":{"a.py":m.sha(b"old")},"lock_sha256":"lock","snapshot_sha256":"filters"}),
             "receipt":m.canonical({"revision":m.OLD_C005,"status":"local_fetch_ready_external_gates_pending"}),
             "gateway_config":m.canonical({"revision":m.OLD_LOCAL,"gateway_uid":123}),
             "gateway_manifest":m.canonical({"revision":m.OLD_LOCAL,"units":{"unit":"hash"}})}
        new=m.new_state(old,{"a.py":b"new","b.py":b"added"},"a"*40)
        c=json.loads(new["c005_manifest"])
        self.assertEqual(c["revision"],m.NEW_C005)
        self.assertEqual(c["files"],{"a.py":m.sha(b"new"),"b.py":m.sha(b"added")})
        self.assertEqual(c["snapshot_sha256"],"filters")
        self.assertEqual(c["lock_sha256"],"lock")
        self.assertEqual(json.loads(new["receipt"])["status"],"installed_smoke_pending")
        self.assertEqual(json.loads(new["gateway_manifest"])["config_sha256"],m.sha(new["gateway_config"]))
    def test_runtime_switch_and_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            old={"a.py":b"old"};new={"a.py":b"new","b.py":b"added"}
            (root/"a.py").write_bytes(b"old")
            # Exercise real atomic writes without requiring CI root.
            def atomic(path,data,**kwargs):
                path.write_bytes(data)
            with patch.object(m,"RUNTIME",root),patch.object(m,"atomic",atomic),patch.object(m.batch.operator,"trusted"):
                m.replace_runtime(new,old)
                self.assertEqual(m.module_map(root),new)
                m.replace_runtime(old,new)
                self.assertEqual(m.module_map(root),old)
                (root/"a.py").write_bytes(b"unrelated")
                with self.assertRaisesRegex(RuntimeError,"runtime_drift"):
                    m.replace_runtime(new,old)
                self.assertEqual((root/"a.py").read_bytes(),b"unrelated")
    def test_candidate_pin_matches_operator(self):
        self.assertEqual(m.batch.operator.C005_REV,m.NEW_C005)

    def test_sibling_pin_transfer_into_separate_object_database(self):
        import subprocess
        def git(path,*args):
            return subprocess.check_output(["git","-C",str(path),*args],stderr=subprocess.DEVNULL,text=True).strip()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"candidate"; target=Path(d)/"installed"
            root.mkdir()
            git(root,"init","-b","main")
            git(root,"config","user.email","fixture@example.org")
            git(root,"config","user.name","Fixture")
            (root/"src").mkdir(); (root/"src/runtime.py").write_text("old")
            git(root,"add","."); git(root,"commit","-m","base")
            base=git(root,"rev-parse","HEAD")
            subprocess.check_call(["git","clone","--no-local",str(root),str(target)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            (root/"src/runtime.py").write_text("new")
            git(root,"commit","-am","runtime")
            c005=git(root,"rev-parse","HEAD")
            git(root,"checkout","--detach",base)
            (root/"src/runtime.py").write_text("new")
            (root/"evidence.py").write_text("evidence")
            git(root,"add","."); git(root,"commit","-m","independent evidence")
            evidence=git(root,"rev-parse","HEAD")
            git(target,"fetch","--no-tags",str(root),evidence)
            with self.assertRaises(subprocess.CalledProcessError):
                git(target,"cat-file","-e",c005+"^{commit}")
            with patch.object(m,"PARITY",("src",)):
                m.transfer_pins(target,root,c005,evidence)
            git(target,"cat-file","-e",c005+"^{commit}")
            self.assertEqual(git(target,"rev-parse","HEAD"),base)
            self.assertEqual(git(target,"diff","--name-only",c005,evidence,"--","src"),"")

    def test_public_fault_projection(self):
        from tethys_evidence.gateway_dispatch import public_response
        r=public_response("pdf_text",{"status":"unavailable","error":"operator_review_required","fault_reason":"c005_object_missing"})
        self.assertEqual(r["error"],"operator_review_required")
        self.assertEqual(r["fault_reason"],"c005_object_missing")
        r=public_response("pdf_text",{"status":"unavailable","error":"private path","fault_reason":"private path"})
        self.assertEqual(r["error"],"backend_unavailable")
        self.assertNotIn("fault_reason",r)

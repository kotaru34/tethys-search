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

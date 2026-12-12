import ast
import json
from pathlib import Path
import types
import unittest
from unittest.mock import Mock
from tethys_quality.profile_fetch_migration import OLD,C005_OLD,C005_NEW,transition
from tethys_quality.product_migration import canonical,sha

class MigrationTests(unittest.TestCase):
    def fixture(self):
        cfg=canonical({"revision":OLD,"gateway_uid":1,"model_uid":2,"consent_uid":3,
                       "profile_search":{"profiles":["private","tor"],"runtime_sha256":"a"*64}})
        return {"settings":b"settings","ingress":b"ingress","local_config":cfg,
                "local_manifest":canonical({"revision":OLD,"config_sha256":sha(cfg),"units":{}}),
                "remote_manifest":canonical({"revision":OLD,"candidate":sha(b"ingress"),"hashes":{}})},canonical({"revision":C005_OLD,"acceptance_revision":C005_OLD,"status":"local_fetch_ready_external_gates_pending"})
    def test_exact_transition(self):
        b,r=self.fixture()
        n,nr=transition(b,r,"b"*40)
        self.assertEqual(n["settings"],b["settings"])
        self.assertEqual(n["ingress"],b["ingress"])
        a=json.loads(n["local_config"])["profile_search"]
        self.assertEqual(a["runtime_sha256"],"a"*64)
        self.assertEqual(a["fetch_profiles"],["private","tor"])
        self.assertEqual(json.loads(nr),json.loads(r)|{"acceptance_revision":C005_NEW})
        with self.assertRaises((ValueError,RuntimeError)):
            transition(b,b"{}","b"*40)
    def test_actual_c005_admission_function(self):
        # Extract the exact pure gate; the installed C005 operator imports
        # fetch-worker dependencies which are not needed for this test.
        source=Path(__file__).resolve().parents[2]/"scripts/c005.py"
        fn=next(x for x in ast.parse(source.read_text()).body if isinstance(x,ast.FunctionDef) and x.name=="check_job_admission")
        def require(ok,message):
            if not ok:
                raise ValueError(message)
        os=types.SimpleNamespace(geteuid=lambda:0)
        scope={"require":require,"os":os}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),str(source),"exec"),scope)
        gate=scope["check_job_admission"]
        gate("standard",False,None)
        for role in ("private","tor"):
            with self.assertRaises(ValueError):
                gate(role,False,None)
            verifier=Mock(return_value=True)
            gate(role,False,verifier)
            verifier.assert_called_once_with(role)
            with self.assertRaises(ValueError):
                gate(role,False,lambda _:False)
            with self.assertRaises(ValueError):
                gate(role,True,verifier)
            os.geteuid=lambda:123
            with self.assertRaises(ValueError):
                gate(role,False,verifier)
            os.geteuid=lambda:0

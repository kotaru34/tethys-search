import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_q16_migrate as q
class ManifestTest(unittest.TestCase):
    def test_exact_only_revision_and_config_hash(self):
        cfg=q.p.canonical({"revision":q.OLD,"gateway_uid":1})
        mf=q.p.canonical({"revision":q.OLD,"config_sha256":q.p.sha(cfg),"units":{"a":"b"}})
        data={"config":cfg,"manifest":mf}
        out=q.switched(data,"a"*40)
        self.assertEqual(json.loads(out["config"]),{"revision":"a"*40,"gateway_uid":1})
        self.assertEqual(json.loads(out["manifest"]),{"revision":"a"*40,"config_sha256":q.p.sha(out["config"]),"units":{"a":"b"}})
        with self.assertRaises(RuntimeError):
            q.switched(data|{"config":cfg+b" "},"a"*40)

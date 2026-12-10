import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_q17_migrate as q
class SelectedMigrationTests(unittest.TestCase):
    def test_exact_baseline_only_and_manifest(self):
        old=q.p.canonical(q.production_settings(["sepiasearch"]))
        cfg=q.p.canonical({"revision":q.OLD,"gateway_uid":1})
        mf=q.p.canonical({"revision":q.OLD,"config_sha256":q.p.sha(cfg),"units":{"a":"b"}})
        data={"settings":old,"config":cfg,"manifest":mf}
        out=q.transition(data,"a"*40)
        self.assertEqual(json.loads(out["settings"]),q.extended_production_settings(["sepiasearch"]))
        self.assertEqual(json.loads(out["manifest"]),{"revision":"a"*40,"config_sha256":q.p.sha(out["config"]),"units":{"a":"b"}})
        with self.assertRaises((ValueError,RuntimeError)):
            q.config_transition(out["settings"])
    def test_trial_does_not_change_production_transport(self):
        cfg=q.trial_config(("sepiasearch",),"a"*64)
        self.assertEqual(cfg["server"]["bind_address"],"127.0.0.1")
        self.assertEqual(cfg["server"]["secret_key"],"a"*64)
        self.assertFalse(cfg["server"]["image_proxy"])
        self.assertEqual(cfg["general"]["instance_name"],"Tethys Search Quality Trial")

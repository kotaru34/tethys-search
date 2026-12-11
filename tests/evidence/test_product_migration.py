import json
from pathlib import Path
import sys
import unittest
from tethys_quality.product_migration import (transition,validate_known_state,invariant_changes,
    OLD_EVIDENCE,OLD_TRANSPORT,C005,sha,canonical)
from tethys_quality.policy import extended_production_settings,family_visual_settings
from tethys_remote.ingress import extend_config
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c003_config

class ProductMigrationTests(unittest.TestCase):
    def setUp(self):
        self.rev="a"*40
        self.bind="10.0.0.10"
        self.family="family.example.org"
        self.baseline=c003_config.nginx_config(self.bind,"10.0.0.11",self.family,"10.0.0.12").encode()
        ingress=extend_config(self.baseline.decode(),self.baseline.decode(),self.bind).encode()
        cfg=canonical({"revision":OLD_EVIDENCE,"gateway_uid":1,"model_uid":2,"consent_uid":3})
        self.before={"settings":canonical(extended_production_settings(["sepiasearch"])),
                     "local_config":cfg,"local_manifest":canonical({"revision":OLD_EVIDENCE,"config_sha256":sha(cfg),"units":{"fixture":"hash"}}),
                     "ingress":ingress,"remote_manifest":canonical({"revision":OLD_TRANSPORT,"baseline":sha(self.baseline),"candidate":sha(ingress),"hashes":{"fixture":"hash"},"units":{"fixture":"hash"},"mode":384,"gid":0})}
    def plan(self,data=None,revision=None):
        return transition(self.before if data is None else data,self.rev if revision is None else revision,self.baseline,self.family,self.bind)
    def test_exact_transition_preserves_other_manifest_fields(self):
        after=self.plan()
        self.assertEqual(json.loads(after["settings"]),family_visual_settings(["sepiasearch"]))
        old=json.loads(self.before["local_config"])
        self.assertEqual(json.loads(after["local_config"]),old|{"revision":self.rev})
        old=json.loads(self.before["local_manifest"])
        self.assertEqual(json.loads(after["local_manifest"]),old|{"revision":self.rev,"config_sha256":sha(after["local_config"])})
        old=json.loads(self.before["remote_manifest"])
        self.assertEqual(json.loads(after["remote_manifest"]),old|{"revision":self.rev,"candidate":sha(after["ingress"])})
        self.assertIn(b"location = /reverse-image",after["ingress"])
        self.assertIn(b"location ~ ^/(image|image_proxy",after["ingress"])
        self.assertEqual(after["ingress"].split(b"    server {")[-1],self.before["ingress"].split(b"    server {")[-1])
    def test_refuses_unrelated_drift(self):
        for key in ("local_config","local_manifest","remote_manifest"):
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.plan(self.before|{key:canonical(json.loads(self.before[key])|{"revision":"b"*40})})
        with self.assertRaises(ValueError):
            self.plan(self.before|{"ingress":self.before["ingress"]+b"\n"})
        changed=json.loads(self.before["settings"])
        changed["server"]["image_proxy"]=True
        with self.assertRaises(ValueError):
            self.plan(self.before|{"settings":canonical(changed)})
        for pin in (OLD_EVIDENCE,OLD_TRANSPORT,C005,"main"):
            with self.assertRaises(ValueError):
                self.plan(revision=pin)
    def test_partial_apply_rollback_only_known_bytes(self):
        after=self.plan()
        validate_known_state(self.before|{"settings":after["settings"],"local_manifest":after["local_manifest"]},self.before,after)
        with self.assertRaises(ValueError):
            validate_known_state(after|{"ingress":b"unknown"},self.before,after)
    def test_expected_invariants_only(self):
        before={"settings":"old","ingress":"old","secret":"same","core":"same","tcp":[80],"firewall":"same"}
        after=before|{"settings":"new","ingress":"new"}
        self.assertEqual(invariant_changes(before,after,"new","new"),[])
        self.assertEqual(invariant_changes(before,after|{"tcp":[443],"firewall":"changed"},"new","new"),["firewall","tcp"])

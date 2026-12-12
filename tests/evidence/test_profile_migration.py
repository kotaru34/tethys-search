import json
import unittest
from tethys_quality.profile_migration import OLD,transition
from tethys_quality.product_migration import canonical,sha,validate_known_state

class ProfileMigrationTest(unittest.TestCase):
    def before(self):
        cfg=canonical({"revision":OLD,"gateway_uid":1,"model_uid":2,"consent_uid":3})
        return {"settings":b"settings","ingress":b"ingress","local_config":cfg,
                "local_manifest":canonical({"revision":OLD,"config_sha256":sha(cfg),"units":{}}),
                "remote_manifest":canonical({"revision":OLD,"candidate":sha(b"ingress"),"hashes":{}})}
    def test_exact_transition_and_rollback(self):
        b=self.before()
        a={"profiles":["private","tor"],"runtime_sha256":"a"*64}
        n=transition(b,"b"*40,a)
        self.assertEqual(n["settings"],b["settings"])
        self.assertEqual(n["ingress"],b["ingress"])
        self.assertEqual(json.loads(n["local_config"])["profile_search"],a)
        self.assertEqual(json.loads(n["local_manifest"])["config_sha256"],sha(n["local_config"]))
        validate_known_state(b|{"local_config":n["local_config"]},b,n)
        with self.assertRaises((ValueError,RuntimeError)):
            validate_known_state(b|{"ingress":b"unknown"},b,n)
    def test_invalid_baseline_and_admission(self):
        b=self.before()
        for bad in ({"profiles":["standard"],"runtime_sha256":"a"*64},{"profiles":[],"runtime_sha256":"a"*64}):
            with self.assertRaises((ValueError,RuntimeError)):
                transition(b,"b"*40,bad)
        with self.assertRaises((ValueError,RuntimeError)):
            transition(b|{"local_config":b"{}"},"b"*40,{"profiles":["tor"],"runtime_sha256":"a"*64})

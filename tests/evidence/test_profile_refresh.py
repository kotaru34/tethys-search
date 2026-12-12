import json
import unittest
from tethys_quality.profile_refresh import OLD,transition
from tethys_quality.product_migration import canonical,sha,validate_known_state
class ProfileRefreshTest(unittest.TestCase):
    def before(self):
        cfg=canonical({"revision":OLD,"gateway_uid":1,"model_uid":2,"consent_uid":3,
                       "profile_search":{"profiles":["private","tor"],"runtime_sha256":"a"*64}})
        return {"settings":b"settings","ingress":b"ingress","local_config":cfg,
                "local_manifest":canonical({"revision":OLD,"config_sha256":sha(cfg),"units":{}}),
                "remote_manifest":canonical({"revision":OLD,"candidate":sha(b"ingress"),"hashes":{}})}
    def test_revision_only_and_seal_preserved(self):
        b=self.before()
        n=transition(b,"b"*40)
        self.assertEqual(n["settings"],b["settings"])
        self.assertEqual(n["ingress"],b["ingress"])
        self.assertEqual(json.loads(n["local_config"]),json.loads(b["local_config"])|{"revision":"b"*40})
        self.assertEqual(json.loads(n["local_manifest"])["config_sha256"],sha(n["local_config"]))
        validate_known_state(b|{"local_config":n["local_config"]},b,n)
    def test_drift_rejected(self):
        b=self.before()
        for bad in (b|{"local_config":b"{}"},b|{"remote_manifest":b"{}"},b|{"ingress":b"other"}):
            with self.assertRaises((ValueError,RuntimeError)):
                transition(bad,"b"*40)
        with self.assertRaises((ValueError,RuntimeError)):
            transition(b,OLD)

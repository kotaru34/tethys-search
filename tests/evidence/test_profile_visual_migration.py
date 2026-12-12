import json
import unittest
from tethys_quality.profile_visual_migration import OLD,transition
from tethys_quality.product_migration import canonical,sha

class MigrationTests(unittest.TestCase):
    def test_revision_only_transition(self):
        a={"profiles":["private","tor"],"fetch_profiles":["private","tor"],"runtime_sha256":"a"*64}
        cfg=canonical({"revision":OLD,"gateway_uid":1,"model_uid":2,"consent_uid":3,"profile_search":a})
        old={"settings":b"settings","ingress":b"ingress","local_config":cfg,
             "local_manifest":canonical({"revision":OLD,"config_sha256":sha(cfg),"units":{}}),
             "remote_manifest":canonical({"revision":OLD,"candidate":sha(b"ingress")})}
        new=transition(old,"b"*40)
        self.assertEqual(new["settings"],old["settings"])
        self.assertEqual(new["ingress"],old["ingress"])
        self.assertEqual(json.loads(new["local_config"])["profile_search"],a|{"visual_profiles":["private","tor"]})
        self.assertEqual(json.loads(new["local_manifest"])["config_sha256"],sha(new["local_config"]))
        with self.assertRaises(ValueError):
            transition(old|{"ingress":b"drift"},"b"*40)

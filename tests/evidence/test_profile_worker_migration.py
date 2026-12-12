import json
import unittest
from tethys_quality.profile_worker_migration import OLD,rebind,validate_known,network_fingerprint
from tethys_quality.product_migration import canonical,sha

class WorkerMigrationTests(unittest.TestCase):
    def fixture(self):
        cfg=canonical({"revision":OLD,"gateway_uid":1,"model_uid":2,"consent_uid":3,
                       "profile_search":{"profiles":["private","tor"],"fetch_profiles":["private","tor"],"runtime_sha256":"a"*64}})
        return {"settings":b"settings","ingress":b"ingress","local_config":cfg,
                "local_manifest":canonical({"revision":OLD,"config_sha256":sha(cfg),"units":{}}),
                "remote_manifest":canonical({"revision":OLD,"candidate":sha(b"ingress"),"hashes":{}})}
    def test_rebind_and_fresh_rollback(self):
        old=self.fixture()
        new=rebind(old,"b"*40,"c"*64)
        restored=rebind(old,OLD,"d"*64)
        self.assertEqual(new["settings"],old["settings"])
        self.assertEqual(new["ingress"],old["ingress"])
        cfg=json.loads(new["local_config"])
        self.assertEqual(cfg["profile_search"]["fetch_profiles"],["private","tor"])
        self.assertEqual(cfg["profile_search"]["runtime_sha256"],"c"*64)
        self.assertEqual(json.loads(new["local_manifest"])["config_sha256"],sha(new["local_config"]))
        self.assertNotEqual(restored["local_config"],old["local_config"])
        self.assertEqual(json.loads(restored["local_config"])["revision"],OLD)
        validate_known(old|{"local_config":new["local_config"]},old,new,restored)
        with self.assertRaises(ValueError):
            validate_known(old|{"ingress":b"drift"},old,new,restored)
        with self.assertRaises(ValueError):
            rebind(old,"b"*40,"bad")
    def test_semantics_ignore_ephemeral_kernel_identity(self):
        roles=("uplink","private","tor")
        a={r:[{"ifname":"lo","ifindex":1,"mtu":65536,"addr_info":[{"family":"inet","local":"127.0.0.1","prefixlen":8,"valid_life_time":10}]}] for r in roles}
        routes={r:[{"dst":"127.0.0.0/8","dev":"lo","expires":2}] for r in roles}
        first=network_fingerprint({}, "a"*64,a,routes)
        a["tor"][0]["ifindex"]=42
        a["tor"][0]["addr_info"][0]["valid_life_time"]=1
        routes["tor"][0]["expires"]=1
        self.assertEqual(first,network_fingerprint({},"a"*64,a,routes))
        routes["tor"][0]["dev"]="eth0"
        self.assertNotEqual(first,network_fingerprint({},"a"*64,a,routes))
        self.assertNotEqual(first,network_fingerprint({},"b"*64,a,routes))

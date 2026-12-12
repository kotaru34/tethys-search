import unittest
from tethys_quality.quality_migration import OLD,transition,validate_known,scope,MUTABLE
from tethys_quality.product_migration import canonical,sha
import json

class QualityTransitionTests(unittest.TestCase):
    def setUp(self):
        config=canonical({"revision":OLD,"identities":{"fixture":123}})
        self.before={"settings":b"settings fixture","ingress":b"ingress fixture","local_config":config,
                     "local_manifest":canonical({"revision":OLD,"config_sha256":sha(config),"units":{"fixture":"hash"}}),
                     "remote_manifest":canonical({"revision":OLD,"candidate":sha(b"ingress fixture"),"hashes":{"fixture":"hash"}})}
        self.rev="a"*40
    def test_only_three_pin_files_change(self):
        after=transition(self.before,self.rev)
        self.assertEqual({k for k in after if after[k]!=self.before[k]},set(MUTABLE))
        self.assertEqual(json.loads(after["local_config"])["identities"],{"fixture":123})
        self.assertEqual(json.loads(after["remote_manifest"])["hashes"],{"fixture":"hash"})
        self.assertEqual(json.loads(after["local_manifest"])["config_sha256"],sha(after["local_config"]))
        validate_known(self.before|{"local_manifest":after["local_manifest"]},self.before,after)
    def test_reject_drift_and_scope(self):
        after=transition(self.before,self.rev)
        with self.assertRaisesRegex(ValueError,"configuration_drift_ingress"):
            validate_known(after|{"ingress":b"unexpected"},self.before,after)
        with self.assertRaisesRegex(ValueError,"baseline_manifest"):
            transition(self.before|{"ingress":b"unexpected"},self.rev)
        paths=["src/tethys_quality/quick.py","src/tethys_evidence/visual_normalize.py"]
        scope(paths)
        for path in ("src/tethys_evidence/thumbnail.py","src/tethys_search/fetch_policy.py","src/tethys_remote/search_web.py","deploy/searxng/settings.yml.example","scripts/c005.py"):
            with self.assertRaisesRegex(ValueError,"quality_scope_changed"):
                scope(paths+[path])

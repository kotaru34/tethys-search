import json
import os
from pathlib import Path
import tempfile
import unittest
from tethys_quality.backup_audit import verify_bundle,scratch_restore,sha

class BackupAuditTests(unittest.TestCase):
    def test_hash_and_private_scratch_restore(self):
        uid=os.geteuid()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"backup";root.mkdir(mode=0o700)
            files={"config":b"config fixture","manifest":b"manifest fixture"}
            for k,v in files.items():
                p=root/(k+".before");p.write_bytes(v);p.chmod(0o600)
            p=root/"metadata.json";p.write_text(json.dumps({"old":"a","new":"b","hashes":{k:sha(v) for k,v in files.items()}}));p.chmod(0o600)
            data=verify_bundle(root,"a","b",owner=uid)
            target=Path(d)/"scratch";target.mkdir(mode=0o700)
            self.assertEqual(scratch_restore(target,data,uid),2)
            self.assertEqual((target/"config.before").read_bytes(),files["config"])
            (root/"config.before").write_bytes(b"corrupted")
            with self.assertRaisesRegex(ValueError,"backup_hash"):
                verify_bundle(root,"a","b",owner=uid)
    def test_reject_escape(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"restore_path"):
                scratch_restore(Path(d),{"../escape":b"x"},os.geteuid())

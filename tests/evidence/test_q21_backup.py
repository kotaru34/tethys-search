import json
import os
from pathlib import Path
import tempfile
import unittest
from tethys_quality.backup_audit import verify_bundle,scratch_restore,rehearse_bundle,private_file,sha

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
            self.assertEqual(scratch_restore(target,data,uid),3)
            self.assertEqual(verify_bundle(target,"a","b",owner=uid),data)
            self.assertEqual((target/"config.before").read_bytes(),files["config"])
            (root/"config.before").write_bytes(b"corrupted")
            with self.assertRaisesRegex(ValueError,"backup_hash"):
                verify_bundle(root,"a","b",owner=uid)
    def test_reject_escape(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(ValueError,"restore_path"):
                scratch_restore(Path(d),{"../escape":b"x"},os.geteuid())

    def test_self_contained_legacy_restore_includes_metadata_and_modules(self):
        uid=os.geteuid()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"backup";root.mkdir(mode=0o700)
            target=Path(d)/"scratch";target.mkdir(mode=0o700)
            (root/"modules").mkdir(mode=0o700)
            names=("owner","c005_manifest","receipt","gateway_config","gateway_manifest")
            files={name:name.encode() for name in names}
            def write(path,data):
                path.write_bytes(data);path.chmod(0o600)
            for name,data in files.items():
                write(root/(name+".before"),data)
            module=b"fixture module"
            write(root/"modules"/"fixture.py",module)
            metadata={"local_old":"a","local_new":"b","files":{k:sha(v) for k,v in files.items()},"modules":{"fixture.py":sha(module)}}
            write(root/"metadata.json",json.dumps(metadata).encode())
            self.assertEqual(rehearse_bundle(root,target,"a","b",legacy=True,owner=uid),7)
            self.assertEqual((target/"metadata.json").read_bytes(),(root/"metadata.json").read_bytes())
            self.assertEqual((target/"modules"/"fixture.py").read_bytes(),module)
            (target/"modules"/"fixture.py").write_bytes(b"corruption")
            with self.assertRaisesRegex(ValueError,"backup_module_hash"):
                verify_bundle(target,"a","b",legacy=True,owner=uid)
    def test_refuse_symlinked_payload(self):
        uid=os.geteuid()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"backup";root.mkdir(mode=0o700)
            for name in ("config","manifest"):
                p=root/(name+".before");p.write_bytes(b"fixture");p.chmod(0o600)
            meta=root/"metadata.json";meta.write_text(json.dumps({"old":"a","new":"b","hashes":{k:sha(b"fixture") for k in ("config","manifest")}}));meta.chmod(0o600)
            (root/"config.before").unlink()
            (root/"config.before").symlink_to(root/"manifest.before")
            with self.assertRaises(OSError):
                verify_bundle(root,"a","b",owner=uid)

    def test_fifo_rejected_without_waiting_for_writer(self):
        uid=os.geteuid()
        with tempfile.TemporaryDirectory() as d:
            fifo=Path(d)/"fifo"
            os.mkfifo(fifo,0o600)
            with self.assertRaisesRegex(ValueError,"backup_file"):
                private_file(fifo,uid)

    def test_auxiliary_revision_is_verified_before_restore(self):
        uid=os.geteuid()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"backup";root.mkdir(mode=0o700)
            target=Path(d)/"scratch";target.mkdir(mode=0o700)
            for name in ("config","manifest"):
                p=root/(name+".before");p.write_bytes(b"fixture");p.chmod(0o600)
            meta=root/"metadata.json"
            meta.write_text(json.dumps({"old":"a","new":"b","c005":"wrong","hashes":{k:sha(b"fixture") for k in ("config","manifest")}}));meta.chmod(0o600)
            with self.assertRaisesRegex(ValueError,"backup_auxiliary_revision"):
                rehearse_bundle(root,target,"a","b",owner=uid,expected_pins={"c005":"expected"})
            self.assertEqual(list(target.iterdir()),[])
            self.assertEqual(rehearse_bundle(root,target,"a","b",owner=uid,expected_pins={"c005":"wrong"}),3)

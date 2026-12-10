import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_ai_accept as accept
import c006_c007_ai_inventory as inventory

def archive(rows):
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode="w") as tf:
        for name,data in rows:
            member=tarfile.TarInfo(name)
            if data is None:
                member.type=tarfile.SYMTYPE
                member.linkname="/etc/shadow"
                tf.addfile(member)
            else:
                member.size=len(data)
                tf.addfile(member,io.BytesIO(data))
    return out.getvalue()

class AIAcceptTests(unittest.TestCase):
    def test_exact_files_and_permissions(self):
        rows=[(name,b"fixture") for name in accept.FILES]
        with tempfile.TemporaryDirectory() as d:
            accept.unpack(archive(rows),Path(d))
            self.assertEqual({p.name for p in Path(d).iterdir()},{x[0] for x in accept.FILES.values()})
            for p in Path(d).iterdir():
                self.assertEqual(p.stat().st_mode&0o777,0o600)
    def test_archive_rejects_missing_duplicate_unexpected_symlink_oversize(self):
        rows=[(name,b"fixture") for name in accept.FILES]
        for bad in (rows[:-1],rows+[rows[0]],rows+[("../secret",b"x")],
                    [(rows[0][0],None)]+rows[1:],
                    [(rows[0][0],b"x"*65537)]+rows[1:]):
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(ValueError):
                    accept.unpack(archive(bad),Path(d))
    def test_route_must_match_configured_ai_source(self):
        with patch.object(accept.sp,"run",return_value=Mock(returncode=0,stdout=b'[{"prefsrc":"10.0.0.12"}]')):
            accept.check_route("10.0.0.10","10.0.0.12")
            with self.assertRaisesRegex(ValueError,"ai_source_mismatch"):
                accept.check_route("10.0.0.10","10.0.0.13")
    def test_private_endpoint(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"config"
            p.write_text(json.dumps({"bind":"10.0.0.10","ai_source":"10.0.0.12"}))
            self.assertEqual(accept.endpoint(p),("10.0.0.10","10.0.0.12"))
            p.write_text(json.dumps({"bind":"8.8.8.8","ai_source":"10.0.0.12"}))
            with self.assertRaises(ValueError):
                accept.endpoint(p)
    def test_ssh_option_injection_rejected(self):
        with patch.object(accept.sp,"Popen") as process:
            for target in ("-oProxyCommand=x","user@host;id","user@host -o x","host"):
                with self.assertRaises(ValueError):
                    accept.fetch(target)
            process.assert_not_called()

class InventoryTests(unittest.TestCase):
    def test_mount_risk(self):
        self.assertTrue(inventory.mount_risk({"Type":"bind","Source":"/var/run/docker.sock","Destination":"/socket"}))
        self.assertTrue(inventory.mount_risk({"Type":"bind","Source":"/etc/tethys-c008-remote","Destination":"/secret"}))
        self.assertFalse(inventory.mount_risk({"Type":"volume","Source":"/var/lib/docker/volumes/app","Destination":"/app/data"}))
    def test_summary_does_not_export_sensitive_config(self):
        result=inventory.container_summary({"Config":{"User":"1000","Env":["PASSWORD=fixture"]},
            "HostConfig":{"Privileged":True,"NetworkMode":"host","CapAdd":["SYS_ADMIN"]},
            "Mounts":[{"Type":"bind","Source":"/root/private","Destination":"/data"}]})
        self.assertTrue(result["privileged"])
        self.assertTrue(result["dangerous_cap_add"])
        self.assertTrue(result["sensitive_bind_or_docker_socket"])
        self.assertNotIn("fixture",str(result))
        self.assertNotIn("/root/private",str(result))

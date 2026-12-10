import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch,Mock
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
import c006_c007_remote_install as install

class RemoteInstallTests(unittest.TestCase):
    def test_restore_refuses_unrelated_changes(self):
        with patch.object(install.inspect,"read",return_value=b"unrelated"),patch.object(install,"atomic") as atomic,patch.object(install,"reload_nginx") as reload:
            with self.assertRaisesRegex(RuntimeError,"config_drift"):
                install.restore(b"old",b"new",0o600,0,("10.0.0.1",))
            atomic.assert_not_called()
            reload.assert_not_called()
    def test_restore_waits_for_live_route_disappearance(self):
        with patch.object(install.inspect,"read",side_effect=[b"new",b"old"]),patch.object(install,"atomic") as atomic,patch.object(install,"reload_nginx") as reload,patch.object(install,"rollback_probe",side_effect=RuntimeError("rollback_reload_unconfirmed")) as probe:
            with self.assertRaisesRegex(RuntimeError,"rollback_reload_unconfirmed"):
                install.restore(b"old",b"new",0o600,0,("10.0.0.1",))
            atomic.assert_called_once_with(install.NGINX,b"old",0o600,0)
            reload.assert_called_once()
            probe.assert_called_once_with(("10.0.0.1",))
    def test_credential_hash_receives_secret_only_on_stdin(self):
        with patch.object(install.secrets,"token_urlsafe",return_value="x"*40),patch.object(install,"command",return_value=b"c008-model:$2y$10$"+b"A"*53+b"\n\n") as cmd:
            password,line=install.auth_pair("model")
            self.assertEqual(password,"x"*40)
            self.assertEqual(line,b"c008-model:$2y$10$"+b"A"*53+b"\n")
            self.assertNotIn(password,str(cmd.call_args.args))
            self.assertEqual(cmd.call_args.kwargs["data"],(password+"\n").encode())
    def test_invalid_bcrypt_output_denied(self):
        for line in (b"c008-model:$2y$10$bad",b"wrong:$2y$10$"+b"A"*53,b"c008-model:$2y$05$"+b"A"*53,b"c008-model:$2y$10$"+b"A"*53+b"\nextra"):
            with patch.object(install,"command",return_value=line):
                with self.assertRaisesRegex(RuntimeError,"bcrypt_output"):
                    install.auth_pair("model")
    def test_no_overwrite_existing_files(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"file"
            p.write_bytes(b"old")
            with self.assertRaises(FileExistsError):
                install.create(p,b"new")
            self.assertEqual(p.read_bytes(),b"old")
            link=Path(d)/"link"
            link.symlink_to(p)
            with self.assertRaises(FileExistsError):
                install.create(link,b"new")
            self.assertEqual(p.read_bytes(),b"old")
    def test_apply_stops_before_mutating_when_preflight_rejects(self):
        with patch.object(install,"command",return_value=b'{"status":"remote_preflight_failed"}'),patch.object(install,"create") as create,patch.object(install,"system") as system:
            with self.assertRaisesRegex(RuntimeError,"remote_preflight_failed"):
                install.apply("a"*40,(),b"old",b"new")
            create.assert_not_called()
            system.assert_not_called()

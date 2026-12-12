import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("product_check",ROOT/"deploy/open-webui/product_check.py")
check=importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

class ProductCheckTests(unittest.TestCase):
    def config(self,root):
        root.chmod(0o700)
        for name in check.NAMES:
            path=root/name
            path.write_bytes(b"synthetic config")
            path.chmod(0o600)
    def test_existing_config_only_and_sanitized_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.config(root)
            before={p.name:p.read_bytes() for p in root.iterdir()}
            row={"code":"import asyncio\n","smoke":"async def native_smoke():\n    return "+repr({"status":"ok","checks":dict.fromkeys(check.CHECKS,True),"probes":{"tech":{"status":"ok","results":1,"error":"private fixture","url":"https://example.org/private"}}})+"\n"}
            result=check.run(check.parse(json.dumps(row).encode()),root)
            self.assertEqual(result["status"],"owui_client_ready")
            self.assertEqual(result["probes"]["tech"],{"status":"ok","results":1})
            self.assertEqual(before,{p.name:p.read_bytes() for p in root.iterdir()})
    def test_missing_and_symlink_config_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.config(root)
            p=root/"ca.pem"
            p.unlink()
            p.symlink_to(root/"client.json")
            with self.assertRaisesRegex(ValueError,"existing_client_file"):
                check.check_config(root)
    def test_incomplete_checks_cannot_claim_ready(self):
        r={"status":"owui_client_ready","checks":{"native_tech":True},"probes":{}}
        self.assertEqual(check.summary(r)["status"],"owui_smoke_failed")
        r["checks"]=dict.fromkeys(check.CHECKS,True)
        r["checks"]["image"]=False
        self.assertEqual(check.summary(r)["status"],"owui_client_ready_media_review")
    def test_unexpected_probe_rejected(self):
        with self.assertRaisesRegex(ValueError,"smoke_schema"):
            check.summary({"checks":{},"probes":{"arbitrary":{"status":"ok"}}})

    def test_upstream_docker_source_mode_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            package=Path(tmp)/"package.json"
            package.write_text('{"version":"0.13.4"}')
            with patch.object(check.importlib.metadata,"version",side_effect=AssertionError("not a wheel")):
                self.assertEqual(check.installed_version(package),"0.13.4")
            package.unlink()
            with patch.object(check.importlib.metadata,"version",return_value="0.13.4"):
                self.assertEqual(check.installed_version(package),"0.13.4")
            package.write_text('{"name":"fixture"}')
            with self.assertRaisesRegex(ValueError,"version_metadata"):
                check.installed_version(package)

    def test_profile_smoke_summary(self):
        r={"checks":dict.fromkeys(check.PROFILE_CHECKS,True),"probes":{"private_search":{"status":"ok","results":1,"url":"https://example.org/private"}}}
        self.assertEqual(check.summary(r,"profiles")["status"],"owui_client_ready")
        self.assertEqual(check.summary(r,"profiles")["probes"]["private_search"],{"status":"ok","results":1})
        r["checks"]["tor_search"]=False
        self.assertEqual(check.summary(r,"profiles")["status"],"owui_smoke_failed")

    def test_profile_media_failure_is_reported_separately(self):
        r={"checks":dict.fromkeys(check.PROFILE_CHECKS,True),"probes":{}}
        r["checks"]["tor_image"]=False
        self.assertEqual(check.summary(r,"profiles")["status"],"owui_client_ready_media_review")
        r["checks"]["tor_onion_search"]=False
        self.assertEqual(check.summary(r,"profiles")["status"],"owui_smoke_failed")

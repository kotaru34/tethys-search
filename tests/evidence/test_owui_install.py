import base64
import importlib.util
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
from build_owui_tool import build
from c006_c007_owui_setup import smoke_source,target
spec=importlib.util.spec_from_file_location("owui_installer",ROOT/"deploy/open-webui/container_install.py")
installer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

def bundle():
    code,_=build()
    return {"connection":{"host":"10.0.0.1","source":"10.0.0.2","files":{k:base64.b64encode(v).decode() for k,v in
            {"ca.pem":b"test ca","model.secret":b"a"*40,"consent.secret":b"b"*40}.items()}},
            "code":code,"smoke":smoke_source()}

class InstallTests(unittest.TestCase):
    def test_exact_inventory_and_private_host(self):
        row=bundle()
        data,code,smoke=installer.parse(json.dumps(row).encode())
        self.assertEqual(set(data),{"ca.pem","model.secret","consent.secret","client.json"})
        self.assertEqual(json.loads(data["client.json"])["host"],"10.0.0.1")
        self.assertIn("async def native_smoke",smoke)
        row["connection"]["host"]="8.8.8.8"
        with self.assertRaises(ValueError):
            installer.parse(json.dumps(row).encode())
    def test_failure_does_not_publish(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            values,code,smoke=installer.parse(json.dumps(bundle()).encode())
            with patch.object(installer,"DATA",root),patch.dict("os.environ",{"DATA_DIR":d}),patch.object(installer,"run_smoke",return_value={"status":"owui_smoke_failed"}):
                with self.assertRaisesRegex(ValueError,"container_smoke_failed"):
                    installer.install(values,code,smoke,{})
                self.assertEqual(list(root.iterdir()),[])
    def test_success_and_drift_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            values,code,smoke=installer.parse(json.dumps(bundle()).encode())
            with patch.object(installer,"DATA",root),patch.dict("os.environ",{"DATA_DIR":d}),patch.object(installer,"run_smoke",return_value={"status":"owui_client_ready"}):
                report={}
                installer.install(values,code,smoke,report)
                self.assertTrue(report["configured"])
                self.assertTrue(installer.same_config(root/"tethys-search",values))
                report={}
                installer.install(values,code,smoke,report)
                self.assertTrue(report["already_configured"])
                changed=values|{"model.secret":b"c"*40}
                with self.assertRaisesRegex(ValueError,"existing_config_requires_review"):
                    installer.install(changed,code,smoke,{})
                self.assertEqual((root/"tethys-search/model.secret").read_bytes(),b"a"*40)
    def test_no_ssh_option_injection(self):
        self.assertEqual(target("admin@host.example"),"admin@host.example")
        for value in ("-oProxyCommand=x","user@a;echo","user@a b"):
            with self.assertRaises(ValueError):
                target(value)

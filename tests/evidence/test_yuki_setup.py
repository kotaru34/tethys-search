import base64
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_yuki_setup as setup
import c006_c007_yuki_install as install
from tethys_remote.toolkit import smoke
from tethys_remote.search_web import TOOL

def export():
    return {"host":"10.0.0.1","source":"10.0.0.2","files":{k:base64.b64encode(v).decode("ascii") for k,v in
            {"ca.pem":b"fixture","model.secret":b"a"*40,"consent.secret":b"b"*40}.items()}}

class BundleTests(unittest.TestCase):
    def test_roundtrip_bundle_and_no_unexpected_files(self):
        raw=setup.bundle("a"*40,export(),"fixture")
        rev,user,host,source,creds,code=install.parse(raw)
        self.assertEqual((rev,user,host,source),("a"*40,"fixture","10.0.0.1","10.0.0.2"))
        self.assertEqual(set(code),install.CODE_NAMES)
        self.assertEqual(json.loads(code["schema.json"]),TOOL)
        row=json.loads(raw)
        row["code"]["../escape"]=base64.b64encode(b"x").decode()
        with self.assertRaises(ValueError):
            install.parse(json.dumps(row).encode())
    def test_secrets_and_endpoint_validation(self):
        for bad in ("127.0.0.1","::1","8.8.8.8"):
            row=export()
            row["host"]=bad
            with self.assertRaises(ValueError):
                install.parse(setup.bundle("a"*40,row,"fixture"))
        row=export()
        row["files"]["consent.secret"]=row["files"]["model.secret"]
        with self.assertRaises(ValueError):
            install.parse(setup.bundle("a"*40,row,"fixture"))
    def test_registry_shape_without_values(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"registry.json"
            original=b'{"tools":{"stickers":{"description":"secret example","schema":"stickers/schema.json","entrypoint":"stickers/sticker.py"}}}'
            p.write_bytes(original)
            r=install.registry_summary(p)
            self.assertEqual(r["recognized_entry_keys"],["description","entrypoint","schema"])
            self.assertFalse(r["search_web_present"])
            self.assertFalse(r["changed"])
            self.assertNotIn("secret example",json.dumps(r))
            self.assertEqual(p.read_bytes(),original)
    def test_root_command_quoted_no_secret(self):
        c=setup.root_command(["/usr/bin/python3","-B","-c","print('fixture')"])
        self.assertIn("sudo -n",c)
        self.assertIn("exec",c)
        self.assertNotIn("model.secret",c)
    def test_ai_smoke_only_six_model_calls(self):
        # Use the actual SearchWeb control flow with simulated model/consent.
        from tethys_remote.search_web import SearchWeb
        with patch("tethys_remote.search_web.RemoteClient") as ctor:
            model,consent=Mock(),Mock()
            ctor.side_effect=[model,consent]
            client=SearchWeb("10.0.0.1","ca","a","b")
        model.search_web.side_effect=[
            {"status":"ok","ranking":"shared_q10","language":"en","results":[{"title":"FRR"}]},
            {"status":"ok","ranking":"shared_q10","results":[{"title":"image"}]},
            {"status":"ok","ranking":"shared_q10","results":[{"title":"video"}]},
            {"status":"ok","markdown":"public text"},
            {"status":"ok","evidence":[{"excerpt":"FreeBSD"}]},
            {"status":"ok","page_count":1}]
        consent.add_attachment.return_value={"status":"ok","attachment_id":"fixture"}
        consent.remove_attachment.return_value={"status":"ok"}
        r=smoke(client)
        self.assertEqual(r["status"],"ai_client_ready")
        self.assertEqual(model.search_web.call_count,6)
        self.assertEqual(consent.add_attachment.call_count,1)
        self.assertEqual(consent.grant_visual.call_count,0)
        self.assertEqual(consent.remove_attachment.call_count,1)
        self.assertNotIn("public text",json.dumps(r))

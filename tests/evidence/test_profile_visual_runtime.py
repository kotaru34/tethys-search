import unittest
from types import SimpleNamespace
from unittest.mock import Mock,MagicMock,patch
from tethys_quality.profile_visual_runtime import network
from tethys_quality.profile_search import validate_admission

class RuntimeTests(unittest.TestCase):
    def config(self):
        return {"profiles":["private","tor"],"fetch_profiles":["private","tor"],
                "visual_profiles":["private","tor"],"runtime_sha256":"a"*64}
    def test_visual_subset(self):
        config=self.config()
        self.assertEqual(validate_admission(config),config)
        with self.assertRaises(ValueError):
            validate_admission(config|{"fetch_profiles":["private"]})
    def test_root_admission_before_worker(self):
        c=Mock()
        unit=Mock()
        row={"operation":"fetch_public_image","url":"https://example.org/a.jpg"}
        with patch("tethys_quality.profile_visual_runtime.os.geteuid",return_value=0):
            with self.assertRaisesRegex(RuntimeError,"profile_visual_not_admitted"):
                network(c,row,"tor",self.config()|{"visual_profiles":[]},unit,list,"python")
            with patch("tethys_quality.profile_visual_runtime.seal_matches",return_value=False):
                with self.assertRaisesRegex(RuntimeError,"profile_runtime_unverified"):
                    network(c,row,"tor",self.config(),unit,list,"python")
        unit.assert_not_called()
        c.c004_state.assert_not_called()
    def test_namespace_and_cleanup(self):
        for role in ("private","tor"):
            c=Mock()
            c.c004_state.return_value=({"blocked_public":[],"address":"192.0.2.2/30","dns":"9.9.9.9"},"core","fp")
            c.mem_available.return_value=4000
            c.guard_exists.return_value=False
            c.account_state.return_value={role:{"uid":42}}
            c.account_processes.return_value=[]
            c.unit_names.return_value=("broker","job")
            c.unit_active.return_value=False
            c.runtime_dir.return_value.exists.return_value=False
            c.RUN=MagicMock()
            c.RUN.__truediv__.return_value.exists.return_value=False
            c.c4cfg.NS={role:"fixture-"+role}
            c.c4cfg.TRANSIT={"tor":("veth","198.19.240.13","198.19.240.14")}
            c.ACCOUNT={role:"fixture"}
            c.C004_SERVICE="fixture.service"
            c.base.inspect_core.return_value="core"
            c.base.fingerprint.return_value="fp"
            unit=Mock(return_value={"status":"ok"})
            row={"operation":"fetch_public_image","url":"https://example.org/a.jpg"}
            # Path instances need the path-join operator and their actual
            # string representation; patch stat only for fixed handles.
            from pathlib import Path
            def stat(path,*args,**kw):
                return SimpleNamespace(st_ino=10 if str(path)=="/proc/1/ns/net" else 20)
            with patch("tethys_quality.profile_visual_runtime.os.geteuid",return_value=0),patch("tethys_quality.profile_visual_runtime.seal_matches",return_value=True),patch.object(Path,"stat",stat):
                result=network(c,row,role,self.config(),unit,list,"python")
            self.assertEqual(result["status"],"ok")
            props=unit.call_args.args[1]
            self.assertIn("NetworkNamespacePath=/run/netns/fixture-"+role,props)
            envelope=unit.call_args.args[4]
            self.assertEqual(envelope["namespace_inode"],20)
            self.assertEqual(envelope["profile"],role)
            self.assertEqual(envelope["tor_proxy"],["198.19.240.13",9050] if role=="tor" else None)
            c.stop_unit.assert_called_once_with(unit.call_args.args[0])

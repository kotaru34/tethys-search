"""Private/Tor identity may renew at request start, never across a policy change."""
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tethys_quality import profile_search as ps

class ProfileRuntimeRebindTests(unittest.TestCase):
    def test_restart_rebinds_both_profiles_but_policy_drift_blocks(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            for role in ps.PROFILES:
                (root/role/"settings").mkdir(parents=True)
                (root/role/"settings/settings.yml").write_text(role)
            ns={"private":"ns-p","tor":"ns-t","uplink":"ns-u"}
            config={"nic":"eth1","address":"192.168.3.2/24"}
            state={"boot":"boot-a","pid":100,"inode":1000,"nft":"firewall-a"}
            address={"ns-u":[{"ifname":"eth1","ifindex":2,"address":"aa:bb:cc:dd:ee:ff",
                         "addr_info":[{"family":"inet","local":"192.168.3.2","prefixlen":24,
                                       "valid_life_time":30,"scope":"global"}]}],
                     "ns-p":[{"ifname":"transit","ifindex":3,"addr_info":[]}],
                     "ns-t":[{"ifname":"transit","ifindex":4,"addr_info":[]}]}
            routes={name:[{"dst":"default","gateway":"192.168.3.1","dev":"eth1","expires":20},
                          {"dst":"192.168.3.0/24","dev":"eth1","scope":"link"}] for name in ns.values()}
            def out(*args):
                return json.dumps(address[args[2]] if "addr" in args else routes[args[2]])
            c=SimpleNamespace(c004_state=lambda:(config,"core",()),c4cfg=SimpleNamespace(NS=ns),
                              c4rt=SimpleNamespace(STATE=root,out=out))
            def path(*args):
                if str(args[0]).startswith("/run/netns"):
                    return SimpleNamespace(stat=lambda:SimpleNamespace(st_ino=state["inode"]))
                return SimpleNamespace(read_text=lambda:state["boot"])
            def worker(_,profile):
                return config,"core",(),"container-"+state["boot"]+profile,state["pid"],state["boot"]
            with patch.object(ps,"Path",side_effect=path),patch.object(ps,"runtime_binding",side_effect=worker),patch(
                "tethys_quality.profile_review.inventory",side_effect=lambda *_:({"isolated":True},state["nft"])):
                initial=ps.runtime_snapshot(c)
                configured={"profiles":["private","tor"],"fetch_profiles":["private","tor"],
                            "visual_profiles":["tor"],**initial}
                state.update(boot="boot-b",pid=200,inode=2000)
                address["ns-u"][0].update(ifindex=99,address="aa:00:11:22:33:44")
                address["ns-u"][0]["addr_info"][0]["valid_life_time"]=1
                for entries in routes.values():
                    entries.reverse()
                current=ps.bind_admission(c,configured)
                self.assertEqual(configured["policy_sha256"],initial["policy_sha256"])
                self.assertNotEqual(current["runtime_sha256"],initial["runtime_sha256"])
                self.assertTrue(ps.seal_matches(c,current))
                self.assertFalse(ps.seal_matches(c,configured))
                # A restart during an operation invalidates its bound identity.
                state.update(boot="boot-c",pid=300,inode=3000)
                self.assertFalse(ps.seal_matches(c,current))
                # Real route/firewall changes never renew automatically.
                routes["ns-u"][1]["gateway"]="192.168.3.254"
                with self.assertRaisesRegex(ps.ProfileRuntimeError,"profile_policy_changed"):
                    ps.bind_admission(c,configured)
                routes["ns-u"][1]["gateway"]="192.168.3.1"
                state["nft"]="firewall-b"
                with self.assertRaisesRegex(ps.ProfileRuntimeError,"profile_policy_changed"):
                    ps.bind_admission(c,configured)
    def test_failed_inventory_is_not_rebound(self):
        config={"profiles":["private","tor"],"runtime_sha256":"a"*64,"policy_sha256":"b"*64}
        with patch.object(ps,"runtime_snapshot",side_effect=ps.ProfileRuntimeError("profile_network_invalid","tor_no_default")):
            with self.assertRaisesRegex(ps.ProfileRuntimeError,"tor_no_default"):
                ps.bind_admission(None,config)
    def test_legacy_config_does_not_silently_adopt_new_policy(self):
        config={"profiles":["tor"],"runtime_sha256":"a"*64}
        with patch.object(ps,"runtime_snapshot",return_value={"runtime_sha256":"b"*64,"policy_sha256":"c"*64}):
            with self.assertRaisesRegex(ps.ProfileRuntimeError,"profile_policy_migration_required"):
                ps.bind_admission(None,config)
if __name__=="__main__":unittest.main()

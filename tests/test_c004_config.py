import ipaddress
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import c004_config as cfg
import c004_runtime as rt
import c003_config

RAW={"nic":"ens19","address":"192.0.2.2/30","gateway":"192.0.2.1",
     "dns":"9.9.9.9","expected_exit":"93.184.216.34","blocked_public":[],
     "router_fail_closed_confirmed":True}
V=cfg.validate(RAW)

class C004Tests(unittest.TestCase):
    def test_validate_rejects_unsafe_inputs(self):
        for k,value in (("nic","eth1; reboot"),("nic","ts4ph"),("nic","lo"),
                        ("gateway","192.0.2.4"),("gateway","192.0.2.2"),
                        ("address","198.19.240.2/30"),("address","2001:db8::1/64"),
                        ("dns","192.168.1.1"),("dns","::1"),("expected_exit","100.64.0.1"),
                        ("router_fail_closed_confirmed",False),("mtu",0),("mtu","1400"),("mtu",True),
                        ("blocked_public",["9.9.9.0/24"])):
            with self.subTest(k=k,value=value),self.assertRaises(ValueError):
                cfg.validate(dict(RAW,**{k:value}))

    def test_blocked_ranges_collapsed_no_overlap(self):
        v=cfg.validate(dict(RAW,address="10.1.2.2/24",gateway="10.1.2.1",
                            blocked_public=["8.8.8.0/24","8.8.8.8/32"]))
        ranges=[ipaddress.IPv4Network(x) for x in cfg.denied(v).split(", ")]
        for i,a in enumerate(ranges):
            self.assertFalse(any(a.overlaps(b) for b in ranges[i+1:]))
        self.assertIn(ipaddress.IPv4Network("10.0.0.0/8"),ranges)
        self.assertIn(ipaddress.IPv4Network("8.8.8.0/24"),ranges)

    def test_worker_profiles_fail_closed(self):
        p=cfg.worker_rules("private",V)
        t=cfg.worker_rules("tor",V)
        for text in (p,t):
            self.assertIn("policy drop",text)
            self.assertIn("meta nfproto ipv6 counter reject",text)
            self.assertIn('oifname "host"',text)
            self.assertIn("tcp sport 8080 ct state established",text)
            self.assertNotIn("policy accept",text)
        self.assertIn("ip daddr 9.9.9.9 udp dport 53 accept",p)
        self.assertIn("tcp dport { 80, 443 } accept",p)
        self.assertNotIn("9050",p)
        self.assertIn("ip daddr 198.19.240.13 tcp dport 9050 accept",t)
        self.assertNotIn("dport 53",t)
        self.assertNotIn("80, 443",t)

    def test_uplink_forward_only_private(self):
        text=cfg.uplink_rules(V)
        self.assertIn('iifname "ts4pg" oifname "ens19"',text)
        self.assertNotIn('iifname "ts4tg" oifname "ens19"',text)
        self.assertIn('oifname "ens19" ip saddr 198.19.240.10 masquerade',text)
        self.assertIn("ip daddr 198.19.240.13 tcp dport 9050",text)
        self.assertIn("policy drop",text)

    def test_host_rules_scoped_and_root_only(self):
        text=cfg.host_rules("br-fixture")
        self.assertIn("meta skuid 0 tcp dport 8080 accept",text)
        self.assertIn('iifname { "ts4ph", "ts4th" } counter drop',text)
        self.assertIn('oifname { "ts4ph", "ts4th" } counter drop',text)
        self.assertIn('iifname "br-fixture" meta nfproto ipv6',text)
        self.assertNotIn("flush ruleset",text)

    def test_settings_isolated_tor_proxy(self):
        root=Path(__file__).resolve().parents[1]
        baseline=c003_config.settings_candidate((root/"deploy/searxng/settings.wikidata.yml.example").read_text())
        p,t=(cfg.settings(baseline,role) for role in ("private","tor"))
        self.assertIn("keep_only:",p)
        self.assertNotIn("socks5",p)
        self.assertNotIn("      - ahmia\n",p)
        self.assertIn("      - ahmia\n",t)
        self.assertIn("using_tor_proxy: true",t)
        self.assertIn("socks5h://198.19.240.13:9050",t)
        self.assertIn("image_proxy: false",t)
        self.assertIn("retries: 0",t)

    def test_torrc_no_ipv6_remote_dns(self):
        text=cfg.torrc("/var/lib/test")
        for line in ("ClientUseIPv6 0","ClientUseIPv4 1","SafeSocks 1",
                     "NoIPv6Traffic","SocksPolicy reject *","DNSPort 0","ControlPort 0",
                     "ClientRejectInternalAddresses 1"):
            self.assertIn(line,text)

    def test_mode_not_reduced_by_umask(self):
        import os
        with tempfile.TemporaryDirectory() as d:
            old=os.umask(0o077)
            try:
                p=Path(d)/"config"
                rt.settings_file(p,"example",0o644)
                self.assertEqual(p.stat().st_mode & 0o777,0o644)
                with self.assertRaises(FileExistsError):
                    rt.settings_file(p,"overwrite",0o644)
            finally:
                os.umask(old)

    def test_runtime_private_exit_checks_expected(self):
        with patch.object(rt,"container_exit",return_value=V["expected_exit"]):
            rt.private_exit(V)
        with patch.object(rt,"container_exit",return_value="1.1.1.1"):
            with self.assertRaisesRegex(rt.Gate,"exit IPv4 mismatch"):
                rt.private_exit(V)

    def test_path_mtu_default_and_validation(self):
        self.assertEqual(cfg.validate(RAW)["mtu"],1400)
        self.assertEqual(cfg.validate(dict(RAW,mtu=1280))["mtu"],1280)

import sys
import unittest
from unittest.mock import patch, MagicMock
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import c003_config as cfg
import c003_edge as edge
import c003

VALUES = ("192.168.254.2","192.168.254.3","family.example.test","192.168.254.4")
HASHES = {n:"$2y$10$"+"A"*53 for n in ("family1","family2")}

class C003ConfigTests(unittest.TestCase):
    def test_explicit_private_ipv4(self):
        for addr in ("0.0.0.0","127.0.0.1","1.1.1.1","::1","10.0.0.1/24","10.0.0.1; drop"):
            with self.subTest(addr=addr),self.assertRaises(ValueError):
                cfg.private_ipv4(addr)
        self.assertEqual(cfg.private_ipv4("10.0.0.2"),"10.0.0.2")

    def test_dns_and_injection_rejected(self):
        for host in ("https://example.test","example.test:443","example.test\nrespond 200","a..test","*.test","-a.test"):
            with self.subTest(host=host),self.assertRaises(ValueError):
                cfg.hostname(host)
        self.assertEqual(cfg.hostname("SEARCH.Example.Test."),"search.example.test")

    def test_distinct_roles(self):
        with self.assertRaises(ValueError):
            cfg.inputs(VALUES[0],VALUES[0],*VALUES[2:])
        with self.assertRaises(ValueError):
            cfg.inputs(*VALUES[:3],VALUES[1])

    def test_firewall_scoped(self):
        text = cfg.nft_rules(VALUES[0],VALUES[1],VALUES[3])
        self.assertIn("destroy table inet tethys_c003",text)
        self.assertIn("ip daddr 192.168.254.2 ip saddr 192.168.254.3 tcp dport 18443 accept",text)
        self.assertIn("ip daddr 192.168.254.2 ip saddr 192.168.254.4 tcp dport 18444 accept",text)
        self.assertIn("tcp dport { 18443, 18444 } drop",text)
        self.assertNotIn("flush ruleset",text)

    def test_nginx_roles_and_limits(self):
        text=cfg.nginx_config(*VALUES)
        self.assertNotIn("0.0.0.0:",text)
        self.assertIn("allow 192.168.254.3;",text)
        self.assertIn("allow 192.168.254.4;",text)
        self.assertIn("server_name 192.168.254.2;",text)
        self.assertIn("deny all;",text)
        self.assertEqual(text.count("auth_basic_user_file"),2)
        self.assertIn("family.htpasswd",text)
        self.assertIn("ai.htpasswd",text)
        self.assertIn("limit_conn family_conn 4;",text)
        self.assertIn("limit_conn ai_conn 2;",text)
        self.assertIn("limit_req_status 429;",text)
        self.assertIn("proxy_set_header Authorization \"\";",text)
        self.assertIn("proxy_pass_request_headers off;",text)
        self.assertIn("image_proxy|favicon_proxy|stats|metrics",text)
        self.assertIn("access_log off;",text)

    def test_caddy_role_credentials(self):
        text=cfg.caddy_sites(*VALUES,HASHES)
        self.assertIn("family1 ",text)
        self.assertIn("family2 ",text)
        self.assertNotIn("yuki ",text)
        self.assertNotIn(":18444",text)
        self.assertEqual(text.count("tls_trust_pool file"),1)
        self.assertEqual(text.count("output discard"),1)
        self.assertNotIn("tls_insecure_skip_verify",text)

    def test_caddy_rejects_hash_injection(self):
        hashes=dict(HASHES, family1="bad\nrespond 200")
        with self.assertRaises(ValueError):
            cfg.caddy_sites(*VALUES,hashes)

    def test_settings_google_deferral_and_privacy(self):
        root=Path(__file__).resolve().parents[1]
        old=(root/"deploy/searxng/settings.wikidata.yml.example").read_text()
        new=cfg.settings_candidate(old)
        self.assertEqual(len(cfg.DEFERRED_GOOGLE),9)
        for engine in cfg.DEFERRED_GOOGLE:
            self.assertIn("      - "+engine+"\n",new)
        for line in ("  image_proxy: false","  limiter: false","    simple_style: black","  contact_url:","  - name: wikipedia","  - name: wikidata","    timeout: 8.0"):
            self.assertIn(line,new)
        self.assertIn("preferences:\n  lock:\n    - image_proxy\n",new)
        with self.assertRaises(ValueError):
            cfg.settings_candidate(old.replace("image_proxy: false","image_proxy: true"))

    def test_edge_import_idempotence_gate(self):
        old=b"example.test {\n    respond 200\n}\n"
        new=edge.render_candidate(old)
        self.assertTrue(new.startswith(old))
        self.assertEqual(new.count(edge.IMPORT.encode()),1)
        with self.assertRaises(edge.Gate):
            edge.render_candidate(new)

class C003StartupTests(unittest.TestCase):
    def test_wait_for_both_listeners_before_auth_probe(self):
        sock = MagicMock()
        with patch.object(c003.socket,"create_connection",side_effect=[ConnectionRefusedError(),sock,sock,sock]) as connect, \
             patch.object(c003.time,"sleep") as sleep, patch.object(c003,"system",return_value=b"active") as system:
            c003.wait_ingress()
        self.assertEqual(connect.call_count,4)
        sleep.assert_called_once_with(0.25)
        system.assert_called_once_with("is-active",c003.SERVICE)

    def test_timeout_without_listener(self):
        with patch.object(c003.time,"monotonic",side_effect=[0,21]), \
             patch.object(c003.socket,"create_connection") as connect:
            with self.assertRaisesRegex(c003.base.GateError,"readiness timed out"):
                c003.wait_ingress()
        connect.assert_not_called()

    def test_recovery_rejects_unrestored_attempt(self):
        old={"revision":c003.RECOVERY_REVISION,"status":"failed","failed_stage":"local_acceptance",
             "error_type":"ConnectionRefusedError","core_restored":False,"image":"fixture"}
        with patch.object(c003,"safe_receipt",return_value=old), \
             patch.object(c003.base,"image_ref",return_value="fixture"):
            with self.assertRaisesRegex(c003.base.GateError,"not the supported restored"):
                c003.recover_state()

    def test_auth_runtime_is_separate_from_private_configuration(self):
        rendered=cfg.nginx_config(*VALUES)
        for role in ("family","ai"):
            self.assertIn("auth_basic_user_file "+cfg.AUTH_RUNTIME+"/"+role+".htpasswd;",rendered)
            self.assertNotIn("auth_basic_user_file "+cfg.STATE+"/"+role+".htpasswd;",rendered)
            self.assertIn("/usr/sbin/runuser -u www-data -- /usr/bin/test -r "+cfg.AUTH_RUNTIME+"/"+role+".htpasswd",c003.UNIT_TEXT)
        self.assertIn("RuntimeDirectoryMode=0755",c003.UNIT_TEXT)
        self.assertNotIn("RuntimeDirectoryMode=",c003.legacy_unit())
        self.assertIn("auth_basic_user_file "+cfg.STATE+"/family.htpasswd;",c003.legacy_nginx(VALUES))

    def test_auth_recovery_exact_receipt(self):
        old={"revision":c003.AUTH_RECOVERY_REVISION,"status":"failed","failed_stage":"local_acceptance",
             "error_type":"GateError","reason":"AI credentials accepted by family UI","core_restored":True}
        self.assertTrue(c003.supported_recovery(old))
        self.assertFalse(c003.supported_recovery(dict(old,reason="unrelated failure")))
        self.assertFalse(c003.supported_recovery(dict(old,core_restored=False)))

    def test_status_gate_reports_real_http_code(self):
        with self.assertRaisesRegex(c003.base.GateError,"expected HTTP 401, got 500"):
            c003.expect_status(500,401,"fixture")

"""Regression: unlimited authenticated AI calls, unchanged browser quotas."""
import importlib.util
from pathlib import Path
import unittest
from tethys_evidence.gateway_local import LocalGateway
from tethys_remote.ingress import extend_config,family_visual_config,remove_ai_rate_limits
from tethys_quality.ai_rate_migration import OLD,transition
from tethys_quality.product_migration import canonical,sha

class AIRateTests(unittest.TestCase):
    def setUp(self):
        self.calls=[]
        def backend(row):
            self.calls.append(row)
            profile=row["profile"]
            return {"status":"ok","profile":profile,"results":[{"profile":profile,
                "url":"https://example.org/","title":"FreeBSD","snippet":"OS","engines":["wikipedia"]}]}
        self.local=LocalGateway(backend,profile_search=("private","tor"))
        self.local.gateway.clock=lambda:100
    def call(self,user,i,profile="standard"):
        return self.local.handle("model",{"action":"execute","user":user,"chat":"fixture",
            "request":{"operation":"search","profile":profile,"category":"wiki","query":f"FreeBSD {i}"}})
    def test_ai_no_per_user_or_global_quota(self):
        for i in range(36):
            profile=("standard","private","tor")[i%3]
            out=self.call("yuki_fixture",i,profile)
            self.assertEqual(out["status"],"ok")
            self.assertEqual(out["profile"],profile)
            self.assertNotIn("budget",out)
        self.assertEqual(len(self.calls),36)
        self.assertEqual(len(self.local.gateway.global_times),0)
        self.assertEqual(self.local.gateway.principals,{})
    def test_family_pool_unchanged_and_not_shared_with_ai(self):
        for n in range(4):
            user="family_"+str(n)*64
            for i in range(6):
                out=self.call(user,i)
                self.assertEqual(out["status"],"ok")
                self.assertIn("budget",out)
            self.assertEqual(self.call(user,7)["error"],"request_budget")
        self.assertEqual(self.call("family_"+"f"*64,0)["error"],"request_budget")
        for i in range(8):
            self.assertEqual(self.call("yuki_fixture",i)["status"],"ok")
        self.assertEqual(len(self.local.gateway.global_times),24)
    def test_real_busy_and_profile_rejection_remain(self):
        self.local.gateway.active.acquire()
        try:
            self.assertEqual(self.call("yuki_fixture",0)["error"],"backend_busy")
        finally:
            self.local.gateway.active.release()
        self.assertEqual(self.call("yuki_fixture",0,"unknown")["status"],"blocked")

class AIRateIngressTests(unittest.TestCase):
    def test_exact_transition(self):
        root=Path(__file__).resolve().parents[2]
        spec=importlib.util.spec_from_file_location("c003_config",root/"scripts/c003_config.py")
        mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        base=mod.nginx_config("10.0.0.10","10.0.0.11","family.example.org","10.0.0.12")
        ext=extend_config(base,base,"10.0.0.10")
        old=family_visual_config(ext,ext,"family.example.org")
        new=remove_ai_rate_limits(old)
        self.assertNotIn("zone=ai_total",new)
        self.assertNotIn("zone=ai_user",new)
        self.assertEqual(new,"".join(l for l in old.splitlines(keepends=True)
            if "zone=ai_total" not in l and "zone=ai_user" not in l))
        self.assertEqual(old.count("limit_conn ai_conn 2;"),new.count("limit_conn ai_conn 2;"))
        self.assertIn("limit_req zone=family_user",new)
        with self.assertRaises(ValueError):
            remove_ai_rate_limits(new)
        cfg=canonical({"revision":OLD,"profile_search":{"profiles":["private","tor"]}})
        before={"settings":b"unchanged","ingress":old.encode(),"local_config":cfg,
            "local_manifest":canonical({"revision":OLD,"config_sha256":sha(cfg)}),
            "remote_manifest":canonical({"revision":OLD,"candidate":sha(old.encode())})}
        after=transition(before,"a"*40)
        self.assertEqual(after["ingress"],new.encode())
        self.assertEqual(after["settings"],before["settings"])
        self.assertIn(sha(new.encode()).encode(),after["remote_manifest"])

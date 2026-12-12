import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tethys_quality.acceptance_workload import (
    budget,cache_observation,rate_observation,resource_safe,workload_complete,restore_rehearsal)
from tethys_quality.quality_migration import OLD,transition
from tethys_quality.product_migration import canonical,sha

class WorkloadTest(unittest.TestCase):
    def row(self,n,hit=False):
        return {"status":"ok","cache_hit":hit,"retrieved_at":"time","results":[{"title":"fixture"}],
                "budget":{"remaining":n,"user_limit":6,"window_seconds":60,"retry_after_seconds":0}}
    def test_budget_and_cache(self):
        r=self.row(5)
        self.assertTrue(budget(r,5))
        self.assertFalse(budget(r,4))
        self.assertTrue(cache_observation(r,self.row(5,True),5))
        self.assertFalse(cache_observation(r,self.row(4,True),5))
        self.assertFalse(cache_observation(r,self.row(5,False),5))
        self.assertFalse(cache_observation(r,self.row(5,True)|{"retrieved_at":"other"},5))
    def test_rate_denial_is_specific(self):
        r=self.row(0)|{"status":"rate_limited","error":"request_budget"}
        r["budget"]["retry_after_seconds"]=12
        self.assertTrue(rate_observation(r))
        self.assertFalse(rate_observation(r|{"error":"backend_busy"}))
        self.assertFalse(rate_observation(r|{"status":"ok"}))
        self.assertFalse(rate_observation(self.row(0)))
    def test_resource_stop(self):
        r={"available_ram_mib":1024,"available_disk_mib":2048,"oom_kill":2}
        self.assertTrue(resource_safe(r,r))
        self.assertFalse(resource_safe(r|{"oom_kill":3},r))
        self.assertFalse(resource_safe(r|{"available_ram_mib":511},r))
    def test_three_waves_no_missing_result(self):
        p={"status":"ok","results":3,"elapsed_ms":2000}
        row={"overlap":True,"backend":p,"gateway":p,"gateway_budget":True,"pdf_ok":True,"pdf_budget":True}
        self.assertTrue(workload_complete([row]*3))
        self.assertFalse(workload_complete([row]*2))
        self.assertFalse(workload_complete([row,row,row|{"pdf_budget":False}]))
        self.assertFalse(workload_complete([row,row,row|{"gateway":p|{"results":0}}]))
    def test_real_staging_rollback_and_forward(self):
        config=canonical({"revision":OLD,"other":"local-only"})
        ingress=b"local-only ingress"
        before={"settings":b"local-only settings","ingress":ingress,"local_config":config,
                "local_manifest":canonical({"revision":OLD,"config_sha256":sha(config)}),
                "remote_manifest":canonical({"revision":OLD,"candidate":sha(ingress)})}
        revision="a"*40
        after=transition(before,revision)
        def atomic(path,data,mode):
            temp=path.with_suffix(".tmp")
            temp.write_bytes(data)
            temp.chmod(mode)
            temp.replace(path)
        with tempfile.TemporaryDirectory() as tmp:
            report=restore_rehearsal(Path(tmp),before,after,revision,atomic)
            self.assertTrue(all(report.values()))
            self.assertEqual(list(Path(tmp).iterdir()),[])
            with self.assertRaises(ValueError):
                restore_rehearsal(Path(tmp),before,after|{"settings":b"bad"},revision,atomic)

if __name__=="__main__":
    unittest.main()

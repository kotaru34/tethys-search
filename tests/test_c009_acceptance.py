import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from tethys_quality.final_acceptance import (
    MIGRATION_KEYS,COMPARISON_KEYS,TLS_KEYS,receipt_checks,resource_summary,
    mem_available,oom_count,psi_totals,search_observation,probe_passed,assess,
    sufficient_start)

class C009AcceptanceTest(unittest.TestCase):
    def receipt(self):
        return {"revision":"r","status":"quality_runtime_ready",
                "checks":dict.fromkeys(MIGRATION_KEYS,True),
                "comparison":{"checks":dict.fromkeys(COMPARISON_KEYS,True)},
                "tls_checks":dict.fromkeys(TLS_KEYS,True),
                "operator_ocr":{"status":"ok","ocr_status":"complete",
                    "ocr_performed":True,"ocr_pages":[1],"ocr_pending_pages":[]}}
    def test_receipt_requires_complete_exact_boolean_evidence(self):
        row=self.receipt()
        self.assertTrue(all(receipt_checks(row,"r").values()))
        self.assertFalse(receipt_checks(row,"wrong")["receipt_pin"])
        row["checks"].pop("lookup_cache")
        self.assertFalse(receipt_checks(row,"r")["migration_checks"])
        row["checks"]["lookup_cache"]=1
        self.assertFalse(receipt_checks(row,"r")["migration_checks"])
        row["operator_ocr"]["ocr_pending_pages"]=[1]
        self.assertFalse(receipt_checks(row,"r")["ocr"])
    def test_malformed_receipt(self):
        self.assertFalse(any(receipt_checks(None,"r").values()))
        row=self.receipt()
        row["comparison"]=[]
        self.assertFalse(receipt_checks(row,"r")["comparison_checks"])
    def test_kernel_metrics(self):
        self.assertEqual(mem_available("MemTotal: 9000000 kB\nMemAvailable: 2097152 kB\n"),2048)
        self.assertEqual(oom_count("foo 1\noom_kill 4\n"),4)
        self.assertEqual(psi_totals("some avg10=0.01 total=123\nfull avg10=0.0 total=4\n"),{"some":123,"full":4})
        for fn,value in ((mem_available,"MemAvailable: 5 MB"),(oom_count,"oom_kill -1"),(psi_totals,"some avg10=0")):
            with self.assertRaises(ValueError):
                fn(value)
    def sample(self,ram=2000,disk=4000,oom=2,psi=10):
        return {"available_ram_mib":ram,"available_disk_mib":disk,"oom_kill":oom,
                "psi":{name:{"some":psi} for name in ("cpu","memory","io")}}
    def test_resource_floors_and_counters(self):
        self.assertTrue(sufficient_start(self.sample()))
        self.assertFalse(sufficient_start(self.sample(ram=1000)))
        self.assertFalse(sufficient_start({"available_ram_mib":True,"available_disk_mib":2000}))
        report=resource_summary([self.sample(),self.sample(ram=400,oom=3,psi=15),self.sample(psi=20,oom=3)])
        self.assertEqual(report["min_available_ram_mib"],400)
        self.assertEqual(report["psi_stall_delta_us"]["cpu"]["some"],10)
        self.assertFalse(report["checks"]["ram_floor"])
        self.assertFalse(report["checks"]["no_observed_oom_kill"])
        with self.assertRaises(ValueError):
            resource_summary([self.sample(),self.sample(oom=1)])
        with self.assertRaises(ValueError):
            resource_summary([self.sample(),self.sample(psi=1)])
    def test_no_raw_search_output(self):
        row=search_observation({"status":"ok","results":[{"url":"private","title":"secret"}]},21)
        self.assertEqual(row,{"status":"ok","results":1,"elapsed_ms":21})
        self.assertTrue(probe_passed(row))
        self.assertFalse(probe_passed(search_observation({"status":"unavailable","results":[{}]},1)))
        self.assertFalse(probe_passed(search_observation({"status":"ok","results":[]},1)))
        self.assertFalse(probe_passed(search_observation({"status":"ok","results":[{}]},31000)))
    def test_final_state_cannot_claim_full_acceptance(self):
        checks=receipt_checks(self.receipt(),"r")
        checks.update(dict.fromkeys(("installed_before","installed_after","runtime_unchanged",
            "family_anonymous_denied","family_cross_origin_denied","native_proxy_paths_denied",
            "backup_integrity"),True))
        probes={key:search_observation({"status":"partial","results":[{}]},1000)
                for key in ("standard_backend","native_gateway")}
        resources=resource_summary([self.sample(),self.sample()])
        self.assertEqual(assess(checks,probes,resources,True),"standard_observed_external_gates_pending")
        self.assertEqual(assess(checks,probes,resources,False),"standard_observation_incomplete")
        self.assertEqual(assess(checks,{},resources,True),"standard_observation_incomplete")
        resources["checks"]["disk_floor"]=False
        self.assertEqual(assess(checks,probes,resources,True),"resource_gate_failed")
        checks.pop("backup_integrity")
        self.assertEqual(assess(checks,probes,resources,True),"acceptance_failed")

if __name__=="__main__":
    unittest.main()

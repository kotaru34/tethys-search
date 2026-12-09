import unittest
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from c006_c007_q_promote import validate_trial,atomic,sha

class PromotionTests(unittest.TestCase):
    def fixture(self):
        rev="a"*40
        return rev,{"revision":rev,"status":"candidate_batch_completed_review_required",
            "checks":dict.fromkeys(("browser_no_unexpected_engines","c005_before","c005_after","same_standard_exit",
              "standard_unchanged","tcp_listeners_unchanged","trial_removed","no_guard_retained","private_api_denied"),True),
            "probes":{"browser":{"checks":dict.fromkeys(("native_pool_parity","browser_home","browser_search_html","experiments_opt_in","search_categories_present"),True)},
            "quality":{"candidate":{k:{"native_target_rank":1} for k in ("frr","pve","german","ukrainian","git_exact","wiki")},
                       "providers":{e:{"status":"ok","engines_returned":[e],"results":20} for e in ("google cse","google cse images")}},
            "api":{"status":"ok","returned_count":5},"lens":{"status":"unavailable"}}}
    def test_trial_gate(self):
        rev,row=self.fixture()
        self.assertTrue(validate_trial(row,rev))
        row["probes"]["quality"]["candidate"]["frr"]["native_target_rank"]=None
        with self.assertRaisesRegex(RuntimeError,"trial_quality"):
            validate_trial(row,rev)
    def test_cse_gate(self):
        rev,row=self.fixture()
        row["probes"]["quality"]["providers"]["google cse"]["engines_returned"]=[]
        with self.assertRaisesRegex(RuntimeError,"trial_cse"):
            validate_trial(row,rev)
    def test_browser_gate(self):
        rev,row=self.fixture()
        row["probes"]["browser"]["checks"]["native_pool_parity"]=False
        with self.assertRaisesRegex(RuntimeError,"trial_browser"):
            validate_trial(row,rev)

    def test_atomic_replaces_without_partial_content(self):
        import os
        from c006_c007_q_promote import atomic,read_regular
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"settings.yml"
            atomic(p,b"old",mode=0o600,uid=os.getuid(),gid=os.getgid())
            atomic(p,b"new")
            self.assertEqual(read_regular(p),b"new")
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            self.assertEqual(list(Path(d).iterdir()),[p])

import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
import c006_c007_q19_migrate as q

class Q19ExitTests(unittest.TestCase):
    def test_exact_exit_statuses(self):
        for status in ("trial_passed_production_unchanged","lookup_runtime_ready_native_update_pending","rolled_back"):
            self.assertEqual(q.exit_code(status),0)
        self.assertEqual(q.exit_code("migration_failed"),1)
        self.assertEqual(q.exit_code("artwork_runtime_ready_native_update_pending"),1)
    def test_prior_receipt_only_for_nonruntime_changes(self):
        receipt={"revision":q.TRIAL_PIN}
        with patch.object(q.m,"git",return_value="scripts/c006_c007_q19_migrate.py\ntests/evidence/test_q19_exit.py"):
            self.assertTrue(q.receipt_compatible(receipt,"a"*40))
        with patch.object(q.m,"git",return_value="src/tethys_quality/quick.py"):
            self.assertFalse(q.receipt_compatible(receipt,"a"*40))
        self.assertFalse(q.receipt_compatible({"revision":"b"*40},"a"*40))

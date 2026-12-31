# A real interrupted run, not a fixture. One process takes the claim for the standard profile
# and is killed before it can release; a second process then meets a claim whose holder no
# longer exists. What actually happens is recorded. The ceiling used here is shorter than the
# declared one so the recovery is reachable inside one observation; the declared value is
# asserted separately, and the code path is the same.
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from tethys_search import fetch_session as fs

HERE = Path(__file__).resolve().parents[2]

class InterruptedRunTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="s3-real-")

    def _child(self):
        return subprocess.Popen([sys.executable, "-c", """
import sys, time
sys.path.insert(0, sys.argv[1])
from tethys_search import fetch_session as fs
fs.STALE_CLAIM_SECONDS = 2
root = sys.argv[2]
print(fs.acquire_lock(root, "standard", "interrupted-run"), flush=True)
time.sleep(30)
""", str(HERE / "src"), self.root])

    def test_a_real_killed_run_leaves_a_claim_that_is_recovered(self):
        child = self._child()
        time.sleep(0.6)
        child.kill()
        child.wait()
        path = fs._lock_path(self.root, "standard")
        holder, age = fs._read_claim(path)
        self.assertEqual(holder, "interrupted-run")
        self.assertIsNotNone(age, "the age of a real claim must be readable")
        # Before the ceiling the claim still blocks; nothing is guessed.
        # The same ceiling the interrupted run used, passed as an observer value rather
        # than changing the declared one for the whole process.
        self.assertFalse(fs.acquire_lock(self.root, "standard", "second-run", stale=2))
        time.sleep(1.6)
        self.assertTrue(fs.acquire_lock(self.root, "standard", "second-run", stale=2))
        # The dead run cannot release a claim it no longer holds.
        self.assertFalse(fs.release_lock(self.root, "standard", "interrupted-run"))

    def test_the_declared_ceiling_is_the_one_used_when_no_observer_sets_it(self):
        self.assertEqual(fs.STALE_CLAIM_SECONDS, 3660)
        clock = [1000.0]
        self.assertTrue(fs.acquire_lock(self.root, "standard", "holder", clock=lambda: clock[0]))
        clock[0] += 3659
        self.assertFalse(fs.acquire_lock(self.root, "standard", "other", clock=lambda: clock[0]))
        clock[0] += 2
        self.assertTrue(fs.acquire_lock(self.root, "standard", "other", clock=lambda: clock[0]))

    def test_two_real_threads_reclaiming_one_stale_claim_produce_one_holder(self):
        clock = [1000.0]
        self.assertTrue(fs.acquire_lock(self.root, "standard", "dead-run", clock=lambda: clock[0]))
        clock[0] += fs.STALE_CLAIM_SECONDS + 1
        results = []
        def reclaim(name):
            results.append((name, fs.acquire_lock(self.root, "standard", name, clock=lambda: clock[0])))
        threads = [threading.Thread(target=reclaim, args=(n,)) for n in ("racer-a", "racer-b")]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(1 for _, ok in results if ok), 1, sorted(results))
        winner = [n for n, ok in results if ok][0]
        holder, _ = fs._read_claim(fs._lock_path(self.root, "standard"))
        self.assertEqual(holder, winner)
        # The loser holds nothing, so it cannot clear the winner's claim.
        loser = [n for n, ok in results if not ok][0]
        self.assertFalse(fs.release_lock(self.root, "standard", loser))

if __name__ == "__main__":
    unittest.main()

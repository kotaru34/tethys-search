"""Offline Q21 concurrency regression against the real dispatcher."""
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest
from unittest.mock import Mock
from tethys_evidence.gateway_contract import Principal,AttachmentVault
from tethys_evidence.gateway_dispatch import Gateway

class CacheConcurrencyTests(unittest.TestCase):
    def test_hot_cache_bypasses_backend_and_preserves_quota(self):
        for status in ("ok","partial","ambiguous"):
            with self.subTest(status=status):
                now=[100.]
                backend=Mock(return_value={"status":status,"lookup_mode":"fast_preview",
                    "evidence":[{"url":"https://example.org/ref","title":"Fixture",
                                 "excerpt":"Public reference fixture"}]})
                g=Gateway(AttachmentVault(),backend,clock=lambda:now[0])
                principal=Principal("fixture-user","fixture-chat")
                request={"operation":"quick_lookup","profile":"standard","query":"Fixture reference"}
                warm=g.execute(request,principal)
                self.assertEqual(warm["status"],status)
                self.assertFalse(warm["cache_hit"])
                self.assertGreaterEqual(warm["cache_remaining_seconds"],60)
                now[0]+=1
                results=[]
                # Holding the backend lock simulates an unrelated running job.
                # All hot-cache readers must still complete without calling it.
                with g.active:
                    with ThreadPoolExecutor(max_workers=4) as executor:
                        for _ in range(3):
                            barrier=threading.Barrier(4,timeout=5)
                            def hit(_):
                                barrier.wait()
                                return g.execute(request,principal)
                            results.extend(executor.map(hit,range(4)))
                    self.assertEqual(g.execute(request,Principal("fixture-user","different-chat"))["error"],"backend_busy")
                    self.assertEqual(g.execute(request,Principal("different-user","fixture-chat"))["error"],"backend_busy")
                    self.assertEqual(g.execute(request|{"refresh":True},principal)["error"],"backend_busy")
                    self.assertEqual(g.execute(request|{"profile":"private"},principal)["status"],"blocked")
                self.assertEqual(len(results),12)
                for result in results:
                    self.assertEqual(result["status"],status)
                    self.assertTrue(result["cache_hit"])
                    self.assertEqual(result["evidence"],warm["evidence"])
                    self.assertEqual(result["retrieved_at"],warm["retrieved_at"])
                    self.assertEqual(result["budget"],warm["budget"])
                    self.assertEqual(result["cache_remaining_seconds"],warm["cache_remaining_seconds"]-1)
                # Returned values are independent decoded snapshots.
                results[0]["evidence"][0]["excerpt"]="mutated fixture"
                self.assertEqual(g.execute(request,principal)["evidence"],warm["evidence"])
                backend.assert_called_once()

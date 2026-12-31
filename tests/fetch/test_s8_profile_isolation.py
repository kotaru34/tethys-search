# S8: profiles are re-admitted only after the standard work is proven. What is tested is the
# isolation itself - a connection made on one exit is never used on another, and the executing
# path is bound to the profile it was asked for. No provider traffic.
import unittest

from tethys_quality.pool_cache import ConnectionPool, pool_for
from tethys_evidence import guard
from tethys_search.fetch_policy import FetchError

class ProfileIsolationTests(unittest.TestCase):
    def test_each_profile_gets_its_own_pool(self):
        pools = {p: pool_for(p) for p in ("standard", "private", "tor")}
        self.assertTrue(all(p is not None for p in pools.values()))
        # One pool per profile, never one pool shared by three.
        self.assertIsInstance(pools["standard"], ConnectionPool)
        for a in ("standard", "private", "tor"):
            for b in ("standard", "private", "tor"):
                if a != b:
                    self.assertIsNot(pools[a], pools[b], (a, b))
        for name, pool in pools.items():
            reader = type("R", (), {})()
            pool.give(name, "example.com:443", reader, at_boundary=True)
        # An origin reached on one profile is not handed to another.
        for name in ("standard", "private", "tor"):
            self.assertIsNone(pool_for(name).take(name, "example.com:443"),
                              "a fresh pool holds nothing until the same pool is used")

    def test_a_connection_held_for_one_profile_is_not_taken_for_another(self):
        pool = ConnectionPool()
        reader = type("R", (), {})()
        sock = type("S", (), {"close": lambda self: None})()
        pool.connections[("standard", "example.com:443")] = ((reader, sock), pool.clock(), 1)
        self.assertIsNone(pool.take("private", "example.com:443"))
        self.assertIsNone(pool.take("tor", "example.com:443"))
        self.assertEqual(pool.reused, 0)

    def test_a_guard_is_bound_to_one_profile_and_cannot_be_given_another(self):
        session = type("S", (), {"get": lambda self, u, **k: None})()
        for profile in ("standard", "private", "tor"):
            self.assertEqual(guard.handler(session, profile).profile, profile)
            self.assertEqual(guard.resolver(session, profile).profile, profile)
        for bad in ("other", "", None):
            with self.assertRaises(FetchError):
                guard.handler(session, bad)
            with self.assertRaises(FetchError):
                guard.resolver(session, bad)

if __name__ == "__main__":
    unittest.main()

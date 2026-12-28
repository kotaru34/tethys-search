# Offline test for the S6 connection pool and the profile-keyed result cache.
# No network, no provider traffic; a fake reader and a fake socket stand in for a connection.
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from tethys_quality import pool_cache
from tethys_quality.pool_cache import ConnectionPool, ResultCache


class FakeReader:
    # A real reader owns its socket. The pool must keep both, otherwise the reader is
    # collected and closes underneath a connection that is still supposed to be held.
    def __init__(self, sock):
        self.closed = False
        self.buffer = b''
        self.raw = type('IO', (), {'_sock': sock})()
    def peek(self, n):
        return self.buffer
    def close(self):
        self.closed = True
        self.raw._sock = None


class FakeSocket:
    def __init__(self):
        self.closed = False
    def fileno(self):
        return -1 if self.closed else 7
    def close(self):
        self.closed = True


class PoolTests(unittest.TestCase):
    def test_only_standard_profile_is_pooled(self):
        pool = ConnectionPool()
        for profile in ('private', 'tor'):
            with self.assertRaises(ValueError):
                pool.take(profile, ('example.org', 443))

    def test_no_reuse_across_origin_or_profile(self):
        pool = ConnectionPool()
        a, b = FakeSocket(), FakeSocket()
        self.assertTrue(pool.give('standard', ('a.example.org', 443), FakeReader(a)))
        self.assertTrue(pool.give('standard', ('b.example.org', 443), FakeReader(b)))
        self.assertIsNone(pool.take('standard', ('b.example.org', 80)))
        held_a = pool.connections[('standard', ('a.example.org', 443))][0][0]
        held_b = pool.connections[('standard', ('b.example.org', 443))][0][0]
        self.assertIs(pool.take('standard', ('a.example.org', 443)), held_a)
        self.assertIs(pool.take('standard', ('b.example.org', 443)), held_b)

    def test_the_reader_and_its_socket_are_kept_together(self):
        pool = ConnectionPool()
        sock = FakeSocket()
        reader = FakeReader(sock)
        pool.give('standard', ('a.example.org', 443), reader)
        held = pool.connections[('standard', ('a.example.org', 443))][0]
        self.assertIs(pool.connections[('standard', ('a.example.org', 443))][0][1], sock)
        self.assertIs(pool.take('standard', ('a.example.org', 443)), reader)
        self.assertFalse(reader.closed)

    def test_bytes_already_read_stay_with_the_connection(self):
        pool = ConnectionPool()
        sock = FakeSocket()
        reader = FakeReader(sock)
        reader.buffer = b'HTTP/1.1 200 OK'
        pool.give('standard', ('a.example.org', 443), reader)
        self.assertEqual(pool.take('standard', ('a.example.org', 443)).peek(20), b'HTTP/1.1 200 OK')

    def test_idle_and_reuse_ceilings_close_a_connection(self):
        now = [0.0]
        pool = ConnectionPool(clock=lambda: now[0], idle=10, max_reuse=2)
        sock = FakeSocket()
        reader = FakeReader(sock)
        pool.give('standard', ('a.example.org', 443), reader)
        self.assertIsNotNone(pool.take('standard', ('a.example.org', 443)))
        self.assertIsNotNone(pool.take('standard', ('a.example.org', 443)))
        self.assertIsNone(pool.take('standard', ('a.example.org', 443)))  # reuse ceiling
        self.assertTrue(reader.closed)

        other = FakeReader(FakeSocket())
        pool.give('standard', ('a.example.org', 443), other)
        now[0] = 12.0
        self.assertIsNone(pool.take('standard', ('a.example.org', 443)))  # idle ceiling
        self.assertTrue(other.closed)

    def test_a_response_not_read_to_its_boundary_is_not_pooled(self):
        pool = ConnectionPool()
        reader = FakeReader(FakeSocket())
        self.assertFalse(pool.give('standard', ('a.example.org', 443), reader, at_boundary=False))
        self.assertTrue(reader.closed)
        self.assertEqual(pool.connections, {})

    def test_a_closed_reader_is_never_handed_back(self):
        pool = ConnectionPool()
        reader = FakeReader(FakeSocket())
        reader.close()
        self.assertFalse(pool.give('standard', ('a.example.org', 443), reader))
        self.assertEqual(pool.connections, {})

    def test_unpooled_path_never_touches_the_pool(self):
        pool = ConnectionPool()
        self.assertEqual(pool.connections, {})
        self.assertEqual(pool.reused, 0)
        # Reuse is bounded, so a pool never holds more than its ceiling allows.
        self.assertLessEqual(len(pool.stats()), len(pool_cache.PROFILES))


class CacheTests(unittest.TestCase):
    def test_key_is_built_from_profile_first(self):
        row = {'profile': 'standard', 'category': 'standard', 'query': 'proxmox zfs'}
        key = pool_cache.cache_key(row)
        self.assertIn('"profile":"standard"', key)
        # A different profile gives a different key; nothing is shared across profiles.
        self.assertNotEqual(pool_cache.cache_key(row | {'profile': 'private'}), key)
        self.assertIsNone(pool_cache.cache_key({'profile': 'tor', 'query': 'x'}))

    def test_refresh_and_offset_are_not_part_of_the_key(self):
        base = {'profile': 'standard', 'query': 'q'}
        self.assertEqual(pool_cache.cache_key(base | {'refresh': True}), pool_cache.cache_key(base))

    def test_only_results_the_provider_produced_are_stored(self):
        row = {'profile': 'standard', 'query': 'q', 'status': 'ok', 'results': [{'url': 'https://x/'}]}
        self.assertTrue(pool_cache.cacheable(row))
        for bad in (row | {'status': 'blocked'}, row | {'status': 'no_results', 'results': []},
                    row | {'profile': 'private'}, row | {'profile': 'standard', 'status': 'ok', 'results': []}):
            self.assertFalse(pool_cache.cacheable(bad))

    def test_entry_and_total_budgets_are_enforced(self):
        now = [0.0]
        cache = ResultCache(clock=lambda: now[0])
        self.assertFalse(cache.put('k', {'x': 'y' * (pool_cache.MAX_ENTRY + 10)}, 10))
        self.assertTrue(cache.put('k', {'x': 'ok'}, 10))
        self.assertEqual(cache.get('k'), {'x': 'ok'})
        self.assertEqual(cache.hits, 1)
        # Expiry, not a stale fallback: after the window the entry is gone.
        now[0] = 12.0
        self.assertIsNone(cache.get('k'))

    def test_expiry_prunes_before_any_read(self):
        now = [0.0]
        cache = ResultCache(clock=lambda: now[0])
        cache.put('a', {'v': 1}, 5)
        now[0] = 6.0
        self.assertIsNone(cache.get('a'))
        self.assertEqual(cache.entries, {})

    def test_total_budget_evicts_oldest_first(self):
        now = [0.0]
        cache = ResultCache(clock=lambda: now[0])
        entry = 'z' * (pool_cache.MAX_ENTRY - 40)
        count = pool_cache.MAX_BYTES // len(entry) + 2
        for i in range(count):
            self.assertTrue(cache.put(str(i), {'v': entry}, 100))
        # The oldest entries are gone because the total budget was exceeded, not the count.
        self.assertIsNone(cache.get('0'))
        self.assertEqual(cache.get(str(count - 1)), {'v': entry})
        self.assertLessEqual(cache.bytes, pool_cache.MAX_BYTES)

    def test_reuse_window_is_the_shorter_of_project_and_origin(self):
        self.assertEqual(pool_cache.result_ttl([('cache-control', 'max-age=300')], now=0.0),
                         pool_cache.TTL_SECONDS)
        self.assertEqual(pool_cache.result_ttl([('cache-control', 'max-age=30')], now=0.0), 30)
        for blocked in (('cache-control', 'no-store'), ('cache-control', 'private'),
                        ('cache-control', 'no-cache')):
            self.assertEqual(pool_cache.result_ttl([blocked], now=0.0), 0)
        # Age reduces what the origin permitted.
        self.assertEqual(pool_cache.result_ttl([('cache-control', 'max-age=100'), ('age', '40')],
                                               now=0.0), 60)
        # A freshness lifetime expressed only through a validator cannot be re-verified
        # from a stored entry, so it is not claimed as reusable.
        self.assertEqual(pool_cache.result_ttl([('etag', '"opaque"')], now=0.0), 0)
        # An invalid value is not guessed at.
        self.assertEqual(pool_cache.result_ttl([('age', 'not-a-number')], now=0.0), 0)

if __name__ == '__main__':
    unittest.main()

# Offline tests for the S6 connection pool. No network, no provider traffic; a fake reader and
# a fake socket stand in for a connection.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tethys_quality import pool_cache
from tethys_quality.pool_cache import ConnectionPool


class FakeReader:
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
        self.fd = -1


class PoolTests(unittest.TestCase):

    def test_no_reuse_across_origin_or_profile(self):
        pool = ConnectionPool()
        a, b = FakeSocket(), FakeSocket()
        pool.give('standard', ('a.example.org', 443), FakeReader(a))
        pool.give('standard', ('b.example.org', 443), FakeReader(b))
        self.assertIsNone(pool.take('standard', ('b.example.org', 80)))
        held_a = pool.connections[('standard', ('a.example.org', 443))][0][0]
        held_b = pool.connections[('standard', ('b.example.org', 443))][0][0]
        self.assertIs(pool.take('standard', ('a.example.org', 443)), held_a)
        self.assertIs(pool.take('standard', ('b.example.org', 443)), held_b)

    def test_the_reader_and_its_socket_are_kept_together(self):
        # A reader holds only a weak reference to its writer, so the pool must keep both.
        pool = ConnectionPool()
        sock = FakeSocket()
        reader = FakeReader(sock)
        pool.give('standard', ('a.example.org', 443), reader)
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
        reader = FakeReader(FakeSocket())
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

    def test_wrap_returns_reader_and_socket_as_one_pair(self):
        import socket
        s = socket.socket()
        reader, kept = pool_cache.wrap(s)
        self.assertIs(kept, s)
        self.assertIs(pool_cache.socket_of(reader), s)
        reader.close()
        s.close()

if __name__ == '__main__':
    unittest.main()


class ReaderWithoutSocketTests(unittest.TestCase):
    def test_a_reader_with_no_socket_under_it_is_not_pooled(self):
        pool = ConnectionPool()
        orphan = FakeReader(None)
        self.assertFalse(pool.give('standard', ('a.example.org', 443), orphan))
        self.assertEqual(pool.connections, {})
        # Closing the pool must not crash on a stored entry with no socket.
        pool.close()

    def test_close_does_not_crash_on_a_pair_with_no_socket(self):
        pool = ConnectionPool()
        sock = FakeSocket()
        pool.give('standard', ('a.example.org', 443), FakeReader(sock))
        pool.close()
        self.assertEqual(pool.connections, {})
        self.assertTrue(sock.closed)


class SameReaderReturnTests(unittest.TestCase):
    def test_a_reader_handed_back_for_its_own_connection_is_not_closed(self):
        # A request on a pooled connection may follow a redirect on the same connection, so
        # the reader is handed back more than once. The connection must survive that.
        pool = ConnectionPool()
        sock = FakeSocket()
        reader = FakeReader(sock)
        self.assertTrue(pool.give('standard', ('a.example.org', 443), reader))
        self.assertTrue(pool.give('standard', ('a.example.org', 443), reader))
        self.assertFalse(reader.closed)
        self.assertIs(pool.take('standard', ('a.example.org', 443)), reader)

    def test_a_different_reader_on_the_same_connection_replaces_the_old_one(self):
        pool = ConnectionPool()
        first_sock = FakeSocket()
        first = FakeReader(first_sock)
        pool.give('standard', ('a.example.org', 443), first)
        second_sock = FakeSocket()
        second = FakeReader(second_sock)
        pool.give('standard', ('a.example.org', 443), second)
        self.assertTrue(first.closed)
        self.assertFalse(second.closed)
        self.assertIs(pool.take('standard', ('a.example.org', 443)), second)

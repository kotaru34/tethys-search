# Offline regression test for the S6 read path. No network, no threads: answers are pre-buffered
# on a socket pair. Reuse is observed through the pool, because the pooled object is the buffered
# reader that owns the connection.
import socket
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from tethys_search import fetch_policy as policy
from tethys_search.fetch_transport import Transport
from tethys_quality.pool_cache import ConnectionPool

ORIGIN = ("example.org", 443)
KEY = ("standard", ORIGIN)


def message(body, framing=None):
    framing = framing or (b"Content-Length: " + str(len(body)).encode())
    return b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n" + framing + b"\r\n\r\n" + body


def chunked(body):
    head = b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nTransfer-Encoding: chunked\r\n\r\n"
    return head + hex(len(body))[2:].encode() + b"\r\n" + body + b"\r\n0\r\n\r\n"


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.pool = ConnectionPool()
        self.client, self.server = socket.socketpair()
        self.transport = Transport("standard", "9.9.9.9", pool=self.pool)
        self.transport.resolve = lambda target: "127.0.0.1"
        self.transport.connect = lambda target: self.client

    def tearDown(self):
        self.client.close()
        self.server.close()

    def held(self):
        return self.pool.connections[KEY][0][0]

    def ask(self, answers, path="/"):
        if answers:
            self.server.sendall(b"".join(answers))
        return self.transport.once(policy.target("https://example.org" + path, "standard"), limit=2048)

    def request_bytes(self):
        self.server.settimeout(2)
        return self.server.recv(4096)

    def test_a_framed_response_leaves_the_connection_at_the_boundary(self):
        # Answers for two requests are buffered up front: the first read must stop exactly at
        # the declared length so the second message stays with the connection.
        first, second = message(b"hello"), message(b"ok")
        self.server.sendall(first + second)
        self.assertEqual(self.ask([], "/a").body, b"hello")
        self.assertIn(KEY, self.pool.connections)
        self.assertEqual(self.held().peek(256), second)
        self.assertEqual(self.ask([], "/b").body, b"ok")
        self.assertEqual(self.pool.reused, 1)
        self.assertEqual(self.pool.opened, 1)

    def test_a_chunked_response_is_reused_after_the_final_chunk(self):
        first, second = chunked(b"hello"), message(b"ok")
        self.server.sendall(first + second)
        self.assertEqual(self.ask([], "/a").body, b"hello")
        self.assertIn(KEY, self.pool.connections)
        self.assertEqual(self.held().peek(256), second)
        self.assertEqual(self.ask([], "/b").body, b"ok")
        self.assertEqual(self.pool.reused, 1)

    def test_a_header_only_redirect_ends_at_the_header_block(self):
        self.server.sendall(b"HTTP/1.1 302 Found\r\nLocation: /next\r\n\r\n" + message(b"ok"))
        self.assertEqual(self.ask([], "/a").status, 302)
        self.assertIn(KEY, self.pool.connections)
        self.assertEqual(self.ask([], "/b").body, b"ok")

    def test_an_unframed_body_has_no_boundary_and_is_never_pooled(self):
        # A body with no declared length ends only when the peer stops writing. Closing the
        # write half keeps the request path open and gives the read a real end.
        pool = ConnectionPool()
        self.client, self.server = socket.socketpair()
        self.transport.pool = pool
        self.transport.connect = lambda target: self.client
        self.transport.resolve = lambda target: "127.0.0.1"
        self.server.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\nread to EOF")
        self.server.shutdown(socket.SHUT_WR)
        self.assertEqual(self.ask([], "/a").body, b"read to EOF")
        self.assertEqual(pool.connections, {})

    def test_pooled_requests_ask_for_keep_alive_and_unpooled_for_close(self):
        # The answer is buffered first so the transport's read completes; the request bytes it
        # wrote remain readable on the other end afterwards.
        self.server.sendall(message(b"x"))
        self.assertEqual(self.ask([], "/a").body, b"x")
        self.assertIn(b"Connection: keep-alive", self.request_bytes())

        # Unpooled: the request asks the server to close, and no pool is touched.
        plain = Transport("standard", "9.9.9.9")
        plain.resolve = lambda target: "127.0.0.1"
        plain.connect = lambda target: self.client
        self.server.sendall(message(b"y"))
        self.assertEqual(plain.once(policy.target("https://example.org/b", "standard"), limit=2048).body, b"y")
        self.assertIn(b"Connection: close", self.request_bytes())
        self.assertEqual(len(self.pool.connections), 1)

    def test_origins_and_profiles_never_share_a_connection(self):
        self.server.sendall(message(b"a"))
        self.ask([], "/a")
        self.assertIn(KEY, self.pool.connections)
        self.assertIsNone(self.pool.take("standard", ("other.example.org", 443)))
        # A connection made on this profile is never handed to another, even though both
        # profiles are pooled separately.
        self.assertIsNone(self.pool.take("private", ORIGIN))
        self.assertIs(self.pool.take("standard", ORIGIN), self.held())

if __name__ == "__main__":
    unittest.main()

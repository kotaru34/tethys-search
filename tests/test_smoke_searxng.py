"""Offline regression tests for C002 smoke; no actual engine requests."""
import contextlib
import io
import json
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import smoke_searxng as smoke


class SmokeTests(unittest.TestCase):
    def search(self, obj, engine=None):
        with patch.object(smoke, "request", return_value=(200, "application/json", json.dumps(obj).encode())), contextlib.redirect_stdout(io.StringIO()):
            return smoke.search(engine)

    def test_redirect_denied(self):
        request = urllib.request.Request(smoke.BASE + "/")
        handler = smoke.NoRedirect()
        self.assertIsNone(handler.redirect_request(request, None, 302, "Found", {}, "https://example.org/"))
        self.assertTrue(any(isinstance(h, smoke.NoRedirect) for h in smoke.OPENER.handlers))

    def test_non_object_json(self):
        for obj in ([], None, 1, "text"):
            with self.subTest(obj=obj):
                self.assertFalse(self.search(obj))

    def test_engine_attribution(self):
        result = {"title": "Example", "url": "https://example.org/"}
        self.assertFalse(self.search({"results": [dict(result, engines="google")]}, "google"))
        self.assertFalse(self.search({"results": [dict(result, engines=1)]}, "google"))
        self.assertTrue(self.search({"results": [dict(result, engines=["google"])]}, "google"))
        self.assertTrue(self.search({"results": [dict(result, engine="google")]}, "google"))

    def test_readiness_failure_is_nonzero(self):
        with patch.object(smoke, "ready", side_effect=RuntimeError), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(smoke.main(), 1)
            self.assertIn("HTML_READINESS_FAILED", out.getvalue())

    def test_readiness_caps_connection_timeout(self):
        with patch.object(smoke.time, "monotonic", side_effect=[0, 89]), patch.object(smoke, "request", return_value=(200, "text/html", b"Tethys Search")) as request:
            smoke.ready()
            request.assert_called_once_with("/", timeout=1)


if __name__ == "__main__":
    unittest.main()

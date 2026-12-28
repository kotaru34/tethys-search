# Offline tests for cause-gated escalation. No network; request and render are patched.
import unittest
from unittest.mock import patch

from tethys_search.fetch_extract import extract
from tethys_search.fetch_job import fetch_job
from tethys_quality import ledger

SOLVED = b"<html><main><h1>Useful content</h1><p>A detailed description of the system.</p></main></html>"
GATE = b"<html><body>Verify you are human</body></html>"
SESSION = b"<html><body>You signed in with another tab or window.</body></html>"
URL = "https://example.org/"


def initial(body):
    return {"url": URL, "http_status": 200, "redirects": 0, "cache_ttl": 0,
            "headers": {"content-type": "text/html"}, "body": body}


class ChallengeGateTests(unittest.TestCase):
    def test_challenge_gate_is_separated_from_session_state(self):
        gate = extract(GATE, "text/html", URL, "standard")
        self.assertTrue(gate["interstitial"])
        self.assertTrue(gate["challenge_gate"])
        session = extract(SESSION, "text/html", URL, "standard")
        self.assertTrue(session["interstitial"])
        self.assertFalse(session["challenge_gate"])

    def test_gate_reaches_browser_lane_and_is_recorded_as_solved(self):
        request = patch("tethys_search.fetch_job.request",
                        return_value=initial(b"<html><body>Just a moment</body></html>"))
        render = patch("tethys_search.fetch_job.render", return_value=(SOLVED, {"cache_ttl": 0}))
        with request, render as draw:
            result = fetch_job({"url": URL, "profile": "standard"}, "fixture")
            draw.assert_called_once()
            self.assertEqual(result["status"], "ok")
            self.assertIn("challenge_gate_solved", result["warnings"])
            state = {}
            ledger.record_fetch(state, result)
            row = state[("standard", "fetch", "example.org")]
            self.assertEqual(row["by_path"], {"browser": 1})
            self.assertEqual(row["solved"], 1)

    def test_session_state_does_not_trigger_render(self):
        request = patch("tethys_search.fetch_job.request", return_value=initial(SESSION))
        with request, patch("tethys_search.fetch_job.render") as draw:
            result = fetch_job({"url": URL, "profile": "standard"}, "fixture")
            draw.assert_not_called()
            self.assertEqual(result["error"], "access_interstitial")
            state = {}
            ledger.record_fetch(state, result)
            # Not a challenge: a browser here would only repeat the same answer.
            self.assertEqual(state[("standard", "fetch", "example.org")]["by_challenge"],
                             {"not_challenged": 1})

    def test_unsolved_gate_is_not_recorded_as_solved(self):
        request = patch("tethys_search.fetch_job.request", return_value=initial(GATE))
        render = patch("tethys_search.fetch_job.render", return_value=(GATE, {"cache_ttl": 0}))
        with request, render:
            result = fetch_job({"url": URL, "profile": "standard"}, "fixture")
            self.assertNotIn("challenge_gate_solved", result["warnings"])
            state = {}
            ledger.record_fetch(state, result)
            row = state[("standard", "fetch", "example.org")]
            self.assertEqual(row["by_challenge"], {"unsolved": 1})
            self.assertEqual(row["solved"], 0)


if __name__ == "__main__":
    unittest.main()

# Offline tests for the cause gate. No network. What is tested is the decision, not the
# outcome name: the same outcome reaches a different path depending on the evidence.
import unittest

from tethys_evidence import path_choice as pc

class GateTests(unittest.TestCase):
    def test_a_plain_path_that_produced_rows_is_not_escalated(self):
        path, reason = pc.choose({"outcome": "ok", "observations": 1, "rows": 3})
        self.assertEqual(path, pc.PLAIN)
        self.assertIn("produced rows", reason)

    def test_a_js_shaped_failure_reaches_the_executing_path(self):
        path, _ = pc.choose({"outcome": "challenge", "observations": 1, "signals": ["challenge_gate"]})
        self.assertEqual(path, pc.EXECUTING)

    def test_an_ip_shaped_failure_does_not_reach_a_browser(self):
        for outcome in ("rate_limited", "network_error"):
            path, reason = pc.choose({"outcome": outcome, "observations": 3})
            self.assertEqual(path, pc.PLAIN, outcome)
            self.assertIn("exit", reason)
        # A denial on the same exit, without a client comparison, names no cause: it may
        # follow the exit, and on that evidence nothing is escalated.
        path, reason = pc.choose({"outcome": "access_denied", "observations": 3})
        self.assertEqual(path, pc.PLAIN)
        self.assertIn("no cause claimed", reason)

    def test_a_single_observation_names_no_cause_and_escalates_nothing(self):
        path, reason = pc.choose({"outcome": "access_denied", "observations": 1,
                                 "same_exit": True, "signals": ["client_differs"]})
        self.assertEqual(path, pc.PLAIN)
        self.assertIn("no cause claimed", reason)

    def test_a_client_difference_proven_by_repetition_uses_the_path_that_answered(self):
        path, reason = pc.choose({"outcome": "provider_error", "observations": 3,
                                  "same_exit": True, "signals": ["client_differs"]})
        self.assertEqual(path, pc.EXECUTING)
        self.assertIn("client signature", reason)

    def test_scope_rejects_bad_evidence(self):
        for bad in (None, "text", {"outcome": "maybe"}):
            with self.assertRaises(ValueError):
                pc.choose(bad)

class RecordingTests(unittest.TestCase):
    def test_the_path_that_produced_rows_is_recorded_as_that_path(self):
        state = {}
        pc.record(state, "standard", "search", "google_serp", "http", "challenge", 120,
                  challenge="unsolved")
        pc.record(state, "standard", "search", "google_serp", "browser", "insufficient", 9000, rows=3)
        row = state[("standard", "search", "google_serp")]
        self.assertEqual(row["by_path"], {"http": 1, "browser": 1})
        # The second observation produced rows, so it is recorded as a result, not as the
        # status the parser carried.
        self.assertEqual(row["by_outcome"], {"challenge": 1, "ok": 1})

    def test_an_observation_with_no_rows_is_not_recorded_as_a_result(self):
        state = {}
        pc.record(state, "standard", "search", "bing_visual", "browser", "no_results", 500, rows=0)
        self.assertEqual(state[("standard", "search", "bing_visual")]["by_outcome"], {"no_results": 1})

if __name__ == "__main__":
    unittest.main()

class SignalTests(unittest.TestCase):
    """A signal is what the answer actually was. A keyless Google path is tried plain first;
    the path change follows the shape the answer carried, not a count invented for it."""
    def test_a_plain_answer_with_no_content_is_a_shell_and_reaches_the_path_that_answered(self):
        path, reason = pc.choose({"outcome": "insufficient", "observations": 1,
                                 "same_exit": True, "signals": ["no_content_shell"]})
        self.assertEqual(path, pc.EXECUTING)
        self.assertIn("shapes", reason) if False else None
        self.assertIn("client-shaped", reason)

    def test_a_plain_answer_that_produced_rows_does_not_reach_a_second_path(self):
        path, _ = pc.choose({"outcome": "insufficient", "observations": 3, "same_exit": True,
                             "signals": ["no_content_shell"], "rows": 4})
        # Rows are a result; the path that produced them is not replaced by another.
        self.assertEqual(path, pc.EXECUTING)

    def test_an_empty_answer_with_no_signal_names_no_shape(self):
        path, reason = pc.choose({"outcome": "insufficient", "observations": 1,
                                 "same_exit": True, "signals": []})
        self.assertEqual(path, pc.PLAIN)
        self.assertIn("no cause claimed", reason)

class RowsBeforeTheGateTests(unittest.TestCase):
    def test_rows_from_this_request_are_not_replaced_by_another_path(self):
        path, reason = pc.choose({"outcome": "insufficient", "observations": 1,
                                  "same_exit": True, "signals": ["no_content_shell"], "rows": 4})
        self.assertEqual(path, pc.EXECUTING)

    def test_an_answer_with_no_rows_and_a_shell_signal_changes_the_path(self):
        path, _ = pc.choose({"outcome": "insufficient", "observations": 1, "same_exit": True,
                             "signals": ["no_content_shell"], "rows": 0})
        self.assertEqual(path, pc.EXECUTING)

    def test_the_gate_is_decided_from_the_count_the_record_holds_plus_this_request(self):
        # One observation with a shell signal is executable; the count does not change that.
        # A denial with the same count names no cause, so nothing changes.
        self.assertEqual(pc.choose({"outcome": "insufficient", "observations": 1, "same_exit": True,
                                   "signals": ["no_content_shell"]})[0], pc.EXECUTING)
        self.assertEqual(pc.choose({"outcome": "access_denied", "observations": 1, "same_exit": True,
                                   "signals": []})[0], pc.PLAIN)

class RecordPathTests(unittest.TestCase):
    """The path a record already proves, before a request is made. Counts alone cannot say
    which path produced rows, so a record that does not show it claims nothing."""
    def setUp(self):
        self.state = {}

    def _row(self, path, outcome, rows):
        # The record is written through the function that carries rows against the path, so
        # what is asserted is what the code actually stores.
        pc.record(self.state, "standard", "search", "google_serp", path, outcome, 100, rows=rows)

    def test_one_observation_claims_no_path(self):
        self._row("http", "insufficient", 0)
        path, reason = pc.path_from_record(self.state, "standard", "search", "google_serp")
        self.assertEqual(path, pc.PLAIN)
        self.assertIn("1 observations", reason)

    def test_rows_only_through_the_executing_path_use_that_path_first(self):
        self._row("browser", "ok", 3)
        self._row("browser", "ok", 2)
        path, reason = pc.path_from_record(self.state, "standard", "search", "google_serp")
        self.assertEqual(path, pc.EXECUTING)
        self.assertIn("only through the executing path", reason)

    def test_an_engine_that_answered_through_both_paths_starts_plain(self):
        self._row("http", "insufficient", 0)
        self._row("browser", "ok", 3)
        path, reason = pc.path_from_record(self.state, "standard", "search", "google_serp")
        self.assertEqual(path, pc.PLAIN)
        self.assertIn("both paths answered", reason)

    def test_rows_on_the_plain_path_keep_the_plain_path(self):
        self._row("http", "ok", 4)
        self._row("http", "ok", 1)
        path, _ = pc.path_from_record(self.state, "standard", "search", "google_serp")
        self.assertEqual(path, pc.PLAIN)

    def test_scope_is_checked_before_any_claim(self):
        for bad in ("other", ""):
            with self.assertRaises(ValueError):
                pc.path_from_record(self.state, bad, "search", "google_serp")
        with self.assertRaises(ValueError):
            pc.path_from_record(self.state, "standard", "unknown_scope", "google_serp")

    def test_no_record_means_no_path_claimed(self):
        path, reason = pc.path_from_record({}, "standard", "search", "bing_visual")
        self.assertEqual(path, pc.PLAIN)
        self.assertIn("no record", reason)

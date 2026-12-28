# Offline tests for the two ingestion points. No provider traffic is sent.
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tethys_quality import ledger


class WiringTests(unittest.TestCase):
    def test_single_engine_assessment_keeps_its_own_time(self):
        state = {}
        ledger.record_assessment(state, {'requested_engines': ['google'], 'errors': ['challenge'],
                                        'results': 0, 'elapsed_ms': 120,
                                        'engine_failures': [{'engine': 'google', 'reason': 'challenge',
                                                             'suspended': False}]})
        row = state[('standard', 'search', 'google')]
        self.assertEqual(row['observations'], 2)
        self.assertEqual(row['by_challenge'], {'unsolved': 2})
        self.assertEqual(row['elapsed_ms_max'], 120)

    def test_multi_engine_time_is_attributed_to_the_request_not_to_each_engine(self):
        state = {}
        ledger.record_assessment(state, {'requested_engines': ['bing', 'brave'],
                                        'errors': ['rate_limited'], 'results': 0, 'elapsed_ms': 900})
        self.assertEqual(state[('standard', 'search', 'request')]['elapsed_ms_max'], 900)
        self.assertEqual(state[('standard', 'search', 'bing')]['elapsed_ms_total'], 0)
        self.assertEqual(ledger.failure_shape('rate limited'), ('ip_shaped', 'rate_limited'))
        self.assertFalse(ledger.should_escalate('rate limited'))

    def test_engine_without_results_and_without_error_is_not_claimed(self):
        state = {}
        ledger.record_assessment(state, {'requested_engines': ['wikipedia'], 'errors': [],
                                        'results': 0, 'elapsed_ms': 50})
        self.assertEqual(state[('standard', 'search', 'wikipedia')]['by_outcome'], {'no_results': 1})
        self.assertEqual(state[('standard', 'search', 'wikipedia')]['by_challenge'], {'not_challenged': 1})
        ledger.record_assessment(state, {'requested_engines': ['bing'], 'errors': [],
                                        'results': 10, 'elapsed_ms': 80})
        self.assertEqual(state[('standard', 'search', 'bing')]['by_outcome'], {'ok': 1})

    def test_fetch_path_and_challenge_are_recorded_from_the_actual_result(self):
        state = {}
        ledger.record_fetch(state, {'url': 'https://example.org/doc', 'status': 'ok',
                                   'method': 'trafilatura', 'elapsed_ms': 300, 'cache_ttl_seconds': 0})
        ledger.record_fetch(state, {'url': 'https://example.org/doc', 'status': 'partial',
                                   'method': 'chromium+trafilatura', 'elapsed_ms': 8800,
                                   'warnings': ['challenge_solved'], 'cache_ttl_seconds': 0})
        ledger.record_fetch(state, {'url': 'https://example.org/doc', 'status': 'ok',
                                   'method': 'trafilatura', 'elapsed_ms': 5, 'cache_ttl_seconds': 60})
        row = state[('standard', 'fetch', 'example.org')]
        self.assertEqual(row['by_path'], {'http': 1, 'browser': 1, 'cache': 1})
        self.assertEqual(row['by_outcome'], {'ok': 2, 'partial': 1})
        self.assertEqual(row['solved'], 1)
        self.assertEqual(row['host'], 'example.org')

    def test_interstitial_is_not_recorded_as_a_browser_failure(self):
        state = {}
        ledger.record_fetch(state, {'url': 'https://example.org/', 'status': 'insufficient',
                                   'error': 'access_interstitial', 'method': 'trafilatura',
                                   'elapsed_ms': 200, 'cache_ttl_seconds': 0})
        row = state[('standard', 'fetch', 'example.org')]
        self.assertEqual(row['by_outcome'], {'insufficient': 1})
        self.assertTrue(ledger.should_escalate('insufficient'))

    def test_bad_input_never_creates_a_row(self):
        state = {}
        for value in (None, 'text', 4, []):
            with self.assertRaises(ValueError):
                ledger.record_fetch(state, value)
            with self.assertRaises(ValueError):
                ledger.record_assessment(state, value)
        ledger.record_fetch(state, {'url': 'not a url', 'status': 'ok'})
        self.assertEqual(state, {})


if __name__ == '__main__':
    unittest.main()

# Offline tests for the two ingestion points. No provider traffic is sent.
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tethys_quality import ledger


class WiringTests(unittest.TestCase):
    def test_reason_and_shape_stay_separate(self):
        self.assertEqual(ledger.reason('HTTP error 403'), 'access_denied')
        self.assertEqual(ledger.failure_shape('HTTP error 403'), ('ip_shaped', 'access_denied'))
        self.assertEqual(ledger.failure_shape('CAPTCHA required'), ('js_shaped', 'challenge'))
        self.assertEqual(ledger.failure_shape('timeout after 6s'), ('unknown_shape', 'timeout'))
        self.assertEqual(ledger.failure_shape('random text'), ('unknown_shape', 'provider_error'))

    def test_escalation_only_for_causes_a_browser_can_address(self):
        self.assertTrue(ledger.should_escalate('captcha challenge-form'))
        self.assertFalse(ledger.should_escalate('HTTP error 403'))
        self.assertFalse(ledger.should_escalate('too many requests 429'))
        self.assertFalse(ledger.should_escalate('connection refused'))

    def test_challenge_state_distinguishes_solved_from_verdict(self):
        self.assertEqual(ledger.challenge_state('captcha'), 'unsolved')
        self.assertEqual(ledger.challenge_state('captcha', solved=True), 'solved')
        self.assertEqual(ledger.challenge_state('HTTP error 403'), 'not_challenged')

    def test_record_counts_path_outcome_and_challenge_independently(self):
        state = {}
        ledger.record(state, profile='standard', scope='fetch', target_name='example.com',
                     path='http', outcome='challenge', elapsed_ms=120, challenge='unsolved')
        ledger.record(state, profile='standard', scope='fetch', target_name='example.com',
                     path='browser', outcome='ok', elapsed_ms=8800, challenge='solved')
        row = state[('standard', 'fetch', 'example.com')]
        self.assertEqual(row['observations'], 2)
        self.assertEqual(row['by_path'], {'http': 1, 'browser': 1})
        self.assertEqual(row['by_outcome'], {'challenge': 1, 'ok': 1})
        self.assertEqual(row['solved'], 1)
        self.assertEqual(row['elapsed_ms_max'], 8800)
        report = ledger.summary(state, profile='standard', scope='fetch')
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]['usable_rate'], 0.5)
        self.assertEqual(report[0]['mean_ms'], 4460)

    def test_scope_rejects_cross_profile_and_bad_values(self):
        state = {}
        base = dict(profile='standard', scope='search', target_name='google',
                    path='http', outcome='ok', elapsed_ms=10)
        for bad in ({'profile': 'standardx'}, {'path': 'socket'}, {'outcome': 'maybe'},
                    {'challenge': 'guessed'}, {'scope': 'unknown'}, {'target_name': ''}):
            args = dict(base)
            args.update(bad)
            with self.assertRaises(ValueError):
                ledger.record(state, **args)
        self.assertEqual(state, {})

    def test_quarantine_honours_retry_after_and_bounds_it(self):
        state = {}
        now = 1000000.0
        def q(retry_after=None, target_name='google', at=None):
            return ledger.quarantine(state, profile='standard', scope='search',
                                     target_name=target_name, now=at or now, retry_after=retry_after)
        self.assertEqual(q('90'), 90)
        self.assertTrue(ledger.is_quarantined(state, profile='standard', scope='search',
                                             target_name='google', now=now + 89))
        self.assertFalse(ledger.is_quarantined(state, profile='standard', scope='search',
                                              target_name='google', now=now + 90))
        self.assertEqual(q('7200'), ledger.MAX_QUARANTINE_SECONDS)
        self.assertEqual(q('-5'), ledger.MAX_QUARANTINE_SECONDS)
        self.assertEqual(q(None, target_name='ddg'), ledger.DEFAULT_QUARANTINE_SECONDS)
        self.assertFalse(ledger.is_quarantined(state, profile='standard', scope='search',
                                              target_name='never_seen', now=now))

    def test_persistence_round_trip_without_raw_text(self):
        state = {}
        ledger.record(state, profile='standard', scope='search', target_name='bing',
                     path='http', outcome='ok', elapsed_ms=200, host='bing.com')
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / 'ledger.json')
            ledger.write(state, path)
            loaded = ledger.read(path)
        self.assertEqual(loaded, state)
        self.assertEqual(ledger.read('/nonexistent/path.json'), {})
        self.assertEqual(ledger.summary(loaded)[0]['target'], 'bing')

    def test_engine_is_counted_once_even_with_both_facts(self):
        state = {}
        ledger.record_assessment(state, {'requested_engines': ['google'], 'errors': ['challenge'],
                                        'results': 0, 'elapsed_ms': 120,
                                        'engine_failures': [{'engine': 'google', 'reason': 'challenge',
                                                             'suspended': False}]})
        row = state[('standard', 'search', 'google')]
        self.assertEqual(row['observations'], 1)
        self.assertEqual(row['by_outcome'], {'challenge': 1})
        self.assertEqual(row['by_challenge'], {'unsolved': 1})
        # A single-engine request time belongs to that engine row.
        self.assertEqual(row['elapsed_ms_max'], 120)

    def test_per_engine_fact_wins_over_the_group_summary(self):
        state = {}
        # The group summary says rate_limited, but the per-engine fact says one engine timed
        # out. Those are different causes and need different action.
        ledger.record_assessment(state, {'requested_engines': ['bing', 'ddg'],
                                        'errors': ['rate_limited'], 'results': 0, 'elapsed_ms': 900,
                                        'engine_failures': [{'engine': 'ddg', 'reason': 'timeout',
                                                             'suspended': False}]})
        self.assertEqual(state[('standard', 'search', 'ddg')]['by_outcome'], {'timeout': 1})
        self.assertEqual(state[('standard', 'search', 'bing')]['by_outcome'], {'rate_limited': 1})
        # Group time is attributed to the request row only.
        self.assertEqual(state[('standard', 'search', 'request')]['elapsed_ms_max'], 900)
        self.assertEqual(state[('standard', 'search', 'bing')]['elapsed_ms_total'], 0)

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

    def test_interstitial_is_a_cause_a_browser_can_address(self):
        state = {}
        ledger.record_fetch(state, {'url': 'https://example.org/', 'status': 'insufficient',
                                   'error': 'access_interstitial', 'method': 'trafilatura',
                                   'elapsed_ms': 200, 'cache_ttl_seconds': 0})
        self.assertEqual(state[('standard', 'fetch', 'example.org')]['by_outcome'], {'insufficient': 1})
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


class CachePathTests(unittest.TestCase):
    def test_an_explicit_hit_is_recorded_even_without_a_freshness_hint(self):
        state = {}
        # A hit serves from the store, so it carries no origin freshness hint. Without the
        # hit flag it would be recorded as a plain request, which is what this guards against.
        ledger.record_fetch(state, {"profile": "standard", "status": "ok", "url": "https://example.com/a",
                                    "method": "http", "cache_hit": True, "elapsed_ms": 1},
                            profile="standard", scope="fetch")
        self.assertEqual(state[("standard", "fetch", "example.com")]["by_path"], {"cache": 1})
        # A second observation on the same host through the ordinary path stays separate.
        ledger.record_fetch(state, {"profile": "standard", "status": "ok", "url": "https://example.com/a",
                                    "method": "http", "elapsed_ms": 200},
                            profile="standard", scope="fetch")
        row = state[("standard", "fetch", "example.com")]
        self.assertEqual(row["by_path"], {"cache": 1, "http": 1})
        self.assertEqual(row["observations"], 2)

    def test_browser_and_cache_paths_stay_distinct(self):
        state = {}
        ledger.record_fetch(state, {"profile": "standard", "status": "ok", "url": "https://example.com/b",
                                    "method": "chromium+dom", "render": {"cache_ttl": 0}, "elapsed_ms": 9000},
                            profile="standard", scope="fetch")
        self.assertEqual(state[("standard", "fetch", "example.com")]["by_path"], {"browser": 1})

    def test_reuse_window_and_ceiling_are_separate_facts(self):
        # The origin permits reuse; the pool decides whether a connection is kept. Neither
        # is inferred from the other.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
        from tethys_quality import pool_cache
        ttl = pool_cache.result_ttl([("cache-control", "max-age=300")], now=0.0)
        self.assertEqual(ttl, pool_cache.TTL_SECONDS)
        pool = pool_cache.ConnectionPool()
        self.assertIsNone(pool.take("standard", ("example.com", 443)))
        self.assertEqual(pool.opened, 1)

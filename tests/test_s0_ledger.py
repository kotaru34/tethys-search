# Offline regression tests for the stage S0 measurement ledger. No network, no provider traffic.
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tethys_quality import ledger


class LedgerTests(unittest.TestCase):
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
                     path='http', outcome='challenge', elapsed_ms=120,
                     challenge='unsolved', host='example.com')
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


if __name__ == '__main__':
    unittest.main()

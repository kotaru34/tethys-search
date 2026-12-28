# Offline test for the S0 driver. One fake request stands in for the instance, so no provider
# traffic is sent and no engine is contacted twice for the same reason.
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'scripts'))
import s0_ledger_run as driver
from tethys_quality import ledger
from tethys_quality.measure import CASES


class DriverTests(unittest.TestCase):
    def test_one_engine_per_request_and_no_raw_text_stored(self):
        seen = []

        def request(path, params, timeout=25):
            seen.append(params)
            engine = params.get('engines')
            if engine == 'bing':
                payload = {'results': [{'url': 'https://example.org/a', 'title': 'A',
                                       'content': 'x', 'engines': ['bing']}],
                           'unresponsive_engines': []}
            else:
                payload = {'results': [], 'unresponsive_engines': [[engine, 'HTTP error 403']]}
            return 200, 'application/json', json.dumps(payload)

        state = driver.run(engines=('bing', 'google'), cases=(CASES[1],), state={}, request=request, pause=0)
        self.assertTrue(all(',' not in p['engines'] for p in seen))
        self.assertEqual(seen[0]['format'], 'json')
        targets = {row['target'] for row in ledger.summary(state, scope='search')}
        self.assertEqual(targets, {'bing', 'google'})
        bing = [r for r in ledger.summary(state, scope='search') if r['target'] == 'bing'][0]
        self.assertEqual(bing['by_outcome'], {'ok': 1})
        google = [r for r in ledger.summary(state, scope='search') if r['target'] == 'google'][0]
        self.assertEqual(google['by_outcome'], {'access_denied': 1})
        # The cause is recorded as a decision, not as stored provider text.
        self.assertEqual(ledger.failure_shape('HTTP error 403'), ('ip_shaped', 'access_denied'))
        # The persisted form is what must hold no provider text and no request host.
        with tempfile.TemporaryDirectory() as tmp:
            path = ledger.write(state, str(Path(tmp) / 'ledger.json'))
            stored = Path(path).read_text(encoding='utf-8')
        self.assertNotIn('403', stored)
        self.assertNotIn('fixture', stored)

    def test_quarantine_blocks_the_next_probe_of_a_refused_engine(self):
        state = {}
        now = 1000.0
        self.assertEqual(ledger.quarantine(state, profile='standard', scope='search',
                                          target_name='google', now=now, retry_after='180'), 180)
        self.assertTrue(ledger.is_quarantined(state, profile='standard', scope='search',
                                             target_name='google', now=now + 179))
        self.assertFalse(ledger.is_quarantined(state, profile='standard', scope='search',
                                             target_name='google', now=now + 181))
        # One engine's window does not affect another engine.
        self.assertFalse(ledger.is_quarantined(state, profile='standard', scope='search',
                                             target_name='bing', now=now + 10))


if __name__ == '__main__':
    unittest.main()

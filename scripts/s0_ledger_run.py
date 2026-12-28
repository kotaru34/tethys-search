#!/usr/bin/env python3
# Stage S0 driver: fixed public queries, one engine at a time, results written to the ledger.
# One engine per request so an outcome is attributable to that engine and not to the group.
# No raw provider text is stored. Requires a running SearXNG instance; nothing is changed in it.
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from tethys_quality import ledger
from tethys_quality.measure import CASES

BASE = os.environ.get('TETHYS_SEARCH_BASE', 'http://127.0.0.1:8080')
STATE = os.environ.get('TETHYS_LEDGER', '/var/lib/tethys-search/ledger/standard.json')
ENGINES = ('bing', 'brave', 'mwmbl', 'yahoo', 'google', 'google cse', 'wikipedia')
PAUSE_SECONDS = 0.5


def make_request(base):
    def request(path, params, timeout=25):
        data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(base + path, data=data)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as handle:
                return handle.status, handle.headers.get('content-type', ''), handle.read()
        except urllib.error.HTTPError as error:
            # An engine refusal is data, not something to retry past.
            return error.code, error.headers.get('content-type', ''), error.read()
    return request


def run(base=BASE, engines=ENGINES, cases=None, state=None, quiet=True, request=None, pause=PAUSE_SECONDS):
    # request is injectable so tests can run without provider traffic.
    state = {} if state is None else state
    request = request or make_request(base)
    from tethys_quality.measure import assess
    for case in (cases or CASES):
        for engine in engines:
            report = assess(request, case, (engine,))
            state = ledger.record_assessment(state, report)
            if not quiet:
                print(case[0], engine, report.get('status'), report.get('results'),
                      report.get('error') or '')
            if pause:
                time.sleep(pause)
    return state


if __name__ == '__main__':
    state = run()
    path = ledger.write(state, STATE)
    print('rows:', len(state), 'written to', path)
    for row in ledger.summary(state, scope='search'):
        print(row['target'], row['observations'], row['by_outcome'], row['mean_ms'], 'ms')

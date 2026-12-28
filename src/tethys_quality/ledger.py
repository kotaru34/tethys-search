# Stage S0 measurement ledger: what actually happened per engine and per profile.
# Keeps three facts separate that earlier code merged:
#   access outcome, which path produced the result, whether a challenge was solved.
# Stores only counts, statuses, engine names, hosts and timings. No raw provider error
# text, no query bodies, no cookies, no private addresses. Standard profile only for now.
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit
from .provider_health import classify_reason

PATHS = ('http', 'browser', 'cache')
CHALLENGE_STATES = ('not_challenged', 'avoided', 'solved', 'unsolved')
OUTCOMES = ('ok', 'partial', 'blocked', 'challenge', 'rate_limited', 'access_denied',
            'timeout', 'parser_error', 'network_error', 'suspended', 'no_results',
            'insufficient', 'unavailable', 'provider_error', 'unknown')
# A verdict is not a puzzle; only widget-style challenges can be passed by solving.
VERDICT_REASONS = ('rate_limited', 'access_denied', 'suspended')
# A browser cannot help a failure that followed the exit.
IP_SHAPED = ('rate_limited', 'access_denied', 'network_error')
JS_SHAPED = ('challenge', 'parser_error', 'insufficient')
PROFILES = ('standard', 'private', 'tor')
SCOPES = ('search', 'fetch', 'reverse_image', 'lookup')
DEFAULT_QUARANTINE_SECONDS = 180
MAX_QUARANTINE_SECONDS = 3600


def reason(detail):
    # An already classified outcome is accepted as-is; raw text is classified.
    if isinstance(detail, str) and detail in OUTCOMES:
        return detail
    value, _ = classify_reason(detail)
    return value if value in OUTCOMES else 'unknown'


def failure_shape(detail):
    value = reason(detail)
    if value in IP_SHAPED:
        return 'ip_shaped', value
    if value in JS_SHAPED:
        return 'js_shaped', value
    return 'unknown_shape', value


def challenge_state(detail, solved=False):
    if reason(detail) != 'challenge':
        return 'not_challenged'
    return 'solved' if solved else 'unsolved'


def parse_retry_after(value, now=None):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    base = now if now is not None else time.time()
    try:
        seconds = int(float(text))
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime
            when = parsedate_to_datetime(text)
        except (ValueError, TypeError):
            return None
        seconds = int(when.timestamp() - base)
    if seconds <= 0:
        return 0
    return min(seconds, MAX_QUARANTINE_SECONDS)


def record(state, *, profile, scope, target_name, path, outcome, elapsed_ms,
           challenge='not_challenged', host=None, count=1):
    if profile not in PROFILES:
        raise ValueError('profile_scope')
    if scope not in SCOPES:
        raise ValueError('scope_scope')
    if path not in PATHS:
        raise ValueError('path_scope')
    if outcome not in OUTCOMES:
        raise ValueError('outcome_scope')
    if challenge not in CHALLENGE_STATES:
        raise ValueError('challenge_scope')
    if not isinstance(target_name, str) or not target_name:
        raise ValueError('target_name')
    key = (profile, scope, target_name)
    row = state.get(key)
    if row is None:
        row = {'profile': profile, 'scope': scope, 'target': target_name,
               'observations': 0, 'by_path': {}, 'by_outcome': {}, 'by_challenge': {},
               'elapsed_ms_total': 0, 'elapsed_ms_max': 0, 'solved': 0, 'avoided': 0,
               'quarantine_until': 0}
        state[key] = row
    row['observations'] += int(count)
    row['by_path'][path] = row['by_path'].get(path, 0) + int(count)
    row['by_outcome'][outcome] = row['by_outcome'].get(outcome, 0) + int(count)
    row['by_challenge'][challenge] = row['by_challenge'].get(challenge, 0) + int(count)
    row['elapsed_ms_total'] += int(elapsed_ms)
    row['elapsed_ms_max'] = max(row['elapsed_ms_max'], int(elapsed_ms))
    if challenge == 'solved':
        row['solved'] += int(count)
    elif challenge == 'avoided':
        row['avoided'] += int(count)
    if host:
        row['host'] = host
    return row


def quarantine(state, *, profile, scope, target_name, now=None, retry_after=None):
    # Mark a window instead of retrying; returns seconds remaining.
    key = (profile, scope, target_name)
    row = state.get(key)
    if row is None:
        row = record(state, profile=profile, scope=scope, target_name=target_name,
                     path='http', outcome='unknown', elapsed_ms=0)
    base = now if now is not None else time.time()
    window = parse_retry_after(retry_after, base)
    if window is None:
        window = DEFAULT_QUARANTINE_SECONDS
    row['quarantine_until'] = max(row.get('quarantine_until', 0), base + window)
    return int(row['quarantine_until'] - base)


def is_quarantined(state, *, profile, scope, target_name, now=None):
    row = state.get((profile, scope, target_name))
    if not row:
        return False
    base = now if now is not None else time.time()
    return base < row.get('quarantine_until', 0)


def should_escalate(detail):
    # Cause-gated escalation: only fingerprint or JS-shaped failures reach a browser lane.
    shape, _ = failure_shape(detail)
    return shape == 'js_shaped'


def record_assessment(state, assessment, profile='standard', scope='search'):
    # Consume the existing assessment shape without changing how providers are contacted.
    # Each engine is counted once. A per-engine fact from engine_failures wins over the
    # aggregate summary kind; the whole-request time belongs to the request row, not to
    # every engine in the group.
    if not isinstance(assessment, dict):
        raise ValueError('assessment_shape')
    engines = [x for x in (assessment.get('requested_engines') or []) if isinstance(x, str) and x]
    kinds = [x for x in (assessment.get('errors') or []) if isinstance(x, str)]
    main = kinds[0] if kinds else 'unknown'
    if main not in OUTCOMES:
        main = 'unknown'
    # An empty result list does not prove the engine ran.
    fallback = main if main != 'unknown' else ('ok' if assessment.get('results') else 'no_results')
    per_engine = {}
    for failure in assessment.get('engine_failures') or []:
        if isinstance(failure, dict) and isinstance(failure.get('engine'), str):
            value = failure.get('reason')
            if value in OUTCOMES:
                per_engine[failure['engine']] = value
    elapsed = int(assessment.get('elapsed_ms') or 0)
    for engine in engines:
        outcome_for_engine = per_engine.get(engine) or fallback
        challenge = 'unsolved' if outcome_for_engine == 'challenge' else 'not_challenged'
        record(state, profile=profile, scope=scope, target_name=engine, path='http',
               outcome=outcome_for_engine, elapsed_ms=elapsed if len(engines) == 1 else 0,
               challenge=challenge)
    if len(engines) > 1:
        record(state, profile=profile, scope=scope, target_name='request', path='http',
               outcome=fallback, elapsed_ms=elapsed,
               challenge='unsolved' if fallback == 'challenge' else 'not_challenged')
    return state



def record_fetch(state, result, profile='standard', scope='fetch'):
    if not isinstance(result, dict):
        raise ValueError('fetch_shape')
    url = result.get('url')
    host = host_of(url) if isinstance(url, str) else ''
    if not host:
        return state
    method = str(result.get('method') or '')
    # A hit is recorded against the cache, not against the host that produced the answer
    # earlier. An origin freshness hint is not proof that this answer came from the cache.
    if result.get('cache_hit') is True:
        path = 'cache'
    else:
        path = 'browser' if method.startswith('chromium+') else ('cache' if result.get('cache_ttl_seconds') else 'http')
    outcome = result.get('status') if result.get('status') in OUTCOMES else 'unknown'
    # A solved marker wins over the gate marker; warning order is not trusted.
    warnings = [str(x).casefold() for x in (result.get('warnings') or [])]
    hit = [x for x in warnings if 'captcha' in x or 'challenge' in x]
    # The gate flag can be dropped when the render produced clean text, so the
    # escalation fact is recorded separately from the surviving warnings.
    if any('solved' in x for x in hit) or (result.get('render') and result.get('escalated_gate')):
        challenge = 'solved'
    elif hit:
        challenge = 'unsolved'
    else:
        challenge = 'not_challenged'
    record(state, profile=profile, scope=scope, target_name=host, path=path,
           outcome=outcome, elapsed_ms=int(result.get('elapsed_ms') or 0),
           challenge=challenge, host=host)
    return state


def summary(state, profile=None, scope=None):
    out = []
    for row in state.values():
        if profile and row['profile'] != profile:
            continue
        if scope and row['scope'] != scope:
            continue
        total = row['observations'] or 1
        ok = row['by_outcome'].get('ok', 0)
        out.append({'profile': row['profile'], 'scope': row['scope'], 'target': row['target'],
                    'observations': row['observations'],
                    'usable_rate': round(ok / total, 4),
                    'failure_rate': round((total - ok) / total, 4),
                    'by_path': dict(sorted(row['by_path'].items())),
                    'by_outcome': dict(sorted(row['by_outcome'].items())),
                    'by_challenge': dict(sorted(row['by_challenge'].items())),
                    'mean_ms': round(row['elapsed_ms_total'] / total),
                    'max_ms': row['elapsed_ms_max'],
                    'solved': row['solved'], 'avoided': row['avoided'],
                    'quarantine_until': row.get('quarantine_until', 0)})
    return sorted(out, key=lambda x: (x['profile'], x['scope'], x['target'] or ''))


def host_of(url):
    try:
        return (urlsplit(url).hostname or '').lower()
    except (ValueError, TypeError, AttributeError):
        return ''


def write(state, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    payload = {'|'.join(key): value for key, value in sorted(state.items())}
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(payload, handle, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return str(path)


def read(path):
    state = {}
    if not path or not os.path.exists(path):
        return state
    try:
        with open(path, encoding='utf-8') as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return state
    if not isinstance(raw, dict):
        return state
    for key, row in raw.items():
        parts = key.split('|') if isinstance(key, str) else []
        if len(parts) != 3 or not isinstance(row, dict):
            continue
        state[(parts[0], parts[1], parts[2])] = row
    return state

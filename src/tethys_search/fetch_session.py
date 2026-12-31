# Stage S3: one warm session per profile instead of a fresh browser per request.
#
# Why: challenge values are short-lived but per session. A new browser per request means
# a new challenge per request. Keeping one warm session per exit and reusing its cookies
# turns a per-request gate into a one-time gate.
#
# This is an explicit departure from the earlier no-persistent-profile rule. It is bounded:
# one session per profile, an idle ceiling, a reuse ceiling, and a persisted cookie store
# per profile only. Sessions are never shared across profiles.
import json
import os
import time
from pathlib import Path
from .fetch_policy import FetchError

MAX_SESSIONS_PER_PROFILE = 1
IDLE_SECONDS = 900
MAX_USES = 40
MAX_AGE_SECONDS = 3600
# Client hints are drawn once per profile and kept stable. Rotating per request is worse
# than one coherent identity that keeps passing.
HINT_FILE = 'identity.json'
COOKIE_FILE = 'cookies.json'
# A claim is only distinguishable by its age. A live session cannot outlive MAX_AGE_SECONDS,
# so a claim older than that plus a margin cannot belong to a running session and may be
# cleared. Inside the ceiling, a claim still blocks: recovery must not steal a live slot.
STALE_CLAIM_SECONDS = MAX_AGE_SECONDS + 60


def session_dir(root, profile):
    if profile not in ('standard', 'private', 'tor'):
        raise FetchError('profile_scope')
    path = Path(root) / profile
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_stable_identity(root, profile, draw=None):
    # Return the profile identity, drawn once and reused. draw is the source.
    path = session_dir(root, profile) / HINT_FILE
    if path.exists():
        try:
            with open(path, encoding='utf-8') as handle:
                stored = json.load(handle)
            if isinstance(stored, dict) and stored:
                return stored
        except (OSError, ValueError):
            pass
    if draw is None:
        raise FetchError('no_identity_source')
    identity = draw(profile)
    if not isinstance(identity, dict) or not identity:
        raise FetchError('identity_shape')
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(identity, handle, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return identity


def load_cookies(root, profile):
    path = session_dir(root, profile) / COOKIE_FILE
    if not path.exists():
        return []
    try:
        with open(path, encoding='utf-8') as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []
    return [x for x in raw if isinstance(x, dict) and x.get('name') and x.get('domain')]


def save_cookies(root, profile, cookies):
    if not isinstance(cookies, list):
        raise FetchError('cookie_shape')
    path = session_dir(root, profile) / COOKIE_FILE
    kept = [x for x in cookies if isinstance(x, dict) and x.get('name') and x.get('domain')]
    with open(path, 'w', encoding='utf-8') as handle:
        json.dump(kept, handle, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return len(kept)



def _lock_path(root, profile):
    return session_dir(root, profile) / 'session.lock'


def _read_claim(path):
    # Returns (owner, claimed_at). A claim whose age cannot be read is not guessed at.
    try:
        lines = Path(path).read_text(encoding='utf-8').split('\n')
        return lines[0], float(lines[1])
    except (OSError, ValueError, IndexError):
        return None, None


def _claim(path, owner, now):
    try:
        with open(path, 'x', encoding='utf-8') as handle:
            handle.write(f"{owner}\n{now}")
        return True
    except FileExistsError:
        return False
    except OSError:
        return False


def _take_stale(path, owner, now, observed):
    """Take over a claim whose run no longer exists, so that at most one reclaimer wins.

    An unlink cannot carry that guarantee: two reclaimers can both see the file, both create a
    claim and both believe they hold it — measured 2026-12-29 in a real interrupted run. Two
    things are needed: the takeover is claimed exclusively, and the claim being removed is
    still the one that was judged stale. Without the second, a reclaimer can remove a claim
    another reclaimer had already installed.

    Whoever cannot create the takeover marker, or finds a different claim than the one it
    judged, lost the race and launches nothing.
    """
    marker = str(path) + ".takeover"
    try:
        with open(marker, "x", encoding="utf-8") as handle:
            handle.write(f"{owner}\n{now}")
    except FileExistsError:
        return False
    except OSError:
        return False
    holder, claimed_at = _read_claim(path)
    if (holder, claimed_at) != observed:
        # Something else is there now. It is not this claim to remove.
        try:
            os.unlink(marker)
        except OSError:
            pass
        return False
    try:
        Path(path).unlink()
    except OSError:
        try:
            os.unlink(marker)
        except OSError:
            pass
        return False
    try:
        os.rename(marker, str(path))
    except OSError:
        return False
    return True


def acquire_lock(root, profile, owner, clock=time.monotonic, stale=None):
    # One warm session per profile, guarded across pool instances by the lock file.
    # `stale` is the ceiling in use; the default is the declared one, and an observer may
    # pass a shorter value to see the recovery inside one run. That is stated, not hidden.
    ceiling = STALE_CLAIM_SECONDS if stale is None else int(stale)
    path = _lock_path(root, profile)
    if _claim(path, owner, clock()):
        return True
    holder, claimed_at = _read_claim(path)
    if holder == str(owner):
        return True
    # A claim with no recorded age is not guessed at: it still blocks.
    if claimed_at is not None and clock() - claimed_at > ceiling:
        # The run that claimed it no longer exists. Take the claim; if another reclaimer
        # wins the race, this one is refused and launches nothing. The judgement and the
        # removal are the same observation, so the pair is passed as it was read.
        return _take_stale(path, owner, clock(), (holder, claimed_at))
    return False


def release_lock(root, profile, owner):
    path = _lock_path(root, profile)
    holder, _ = _read_claim(path)
    if holder != str(owner):
        # A claim taken over by a recovery is not this owner's to release.
        return False
    try:
        path.unlink()
        return True
    except (OSError, ValueError):
        return False


class SessionPool:
    """Track warm sessions by profile. Holds no browser itself; the caller binds one.

    backend is an object with open(profile, identity, storage_state, session_id) returning a
    session-like object with cookies() and close(). Tests pass a fake backend, so no browser
    is launched offline.
    """

    def __init__(self, root, backend, *, profile='standard', clock=None, session_id=None):
        self.root = str(root)
        self.backend = backend
        self.profile = profile
        self.clock = clock or time.monotonic
        # The session id is the ledger key, so a replaced session does not inherit
        # the record of the one that was closed.
        self.session_id = session_id or ('session-' + str(id(self)))
        self._open = {}

    def _usable(self, entry, now):
        if entry is None:
            return False
        if now - entry['last_used'] > IDLE_SECONDS:
            return False
        if entry['uses'] >= MAX_USES:
            return False
        if now - entry['opened_at'] > MAX_AGE_SECONDS:
            return False
        return True

    def get(self, quarantine=None):
        # A quarantined profile does not open a session at all; the window is observed.
        now = self.clock()
        if quarantine and quarantine(self.profile, 'browser_session'):
            raise FetchError('quarantined')
        entry = self._open.get(self.profile)
        if entry and not self._usable(entry, now):
            self.close(self.profile)
            entry = None
        if entry:
            entry['uses'] += 1
            entry['last_used'] = now
            return entry
        if len(self._open) >= MAX_SESSIONS_PER_PROFILE:
            raise FetchError('session_cap')
        # The profile slot is claimed before anything is opened, so a second holder does not
        # launch a browser it will not use.
        if not acquire_lock(self.root, self.profile, id(self), self.clock):
            raise FetchError('session_cap')
        identity = load_stable_identity(self.root, self.profile, getattr(self.backend, 'draw', None))
        storage = load_cookies(self.root, self.profile)
        try:
            handle = self.backend.open(self.profile, identity, storage, self.session_id)
        except Exception:
            # A failed launch must not leave the profile slot claimed.
            release_lock(self.root, self.profile, id(self))
            raise
        entry = {'profile': self.profile, 'handle': handle, 'identity': identity,
                 'opened_at': now, 'last_used': now, 'uses': 1, 'restored_cookies': len(storage), 'session_id': self.session_id}
        self._open[self.profile] = entry
        return entry

    def commit_cookies(self, profile=None):
        profile = profile or self.profile
        entry = self._open.get(profile)
        if not entry:
            return 0
        cookies = entry['handle'].cookies()
        return save_cookies(self.root, profile, cookies)

    def close(self, profile=None):
        profile = profile or self.profile
        entry = self._open.pop(profile, None)
        if not entry:
            return False
        release_lock(self.root, profile, id(self))
        try:
            self.commit_cookies(profile)
            entry['handle'].close()
        except Exception:
            pass
        return True

    def stats(self):
        return [{'profile': profile, 'uses': entry['uses'],
                 'age_seconds': round(self.clock() - entry['opened_at']),
                 'idle_seconds': round(self.clock() - entry['last_used']),
                 'restored_cookies': entry['restored_cookies'], 'session_id': entry['session_id']}
                for profile, entry in sorted(self._open.items())]



class PlaywrightBackend:
    # session_id is set by the pool so the ledger can attribute a result to a session.
    "Real backend. One browser process per pool, one context per profile, reused across requests."
    def __init__(self, draw=None, executable=None, args=None):
        self.draw = draw
        self.executable = executable
        self.args = args or []
        self._playwright = None
        self._browser = None
    def open(self, profile, identity, storage_state=None, session_id=None):
        from playwright.sync_api import sync_playwright
        if self._browser is None:
            self._playwright = sync_playwright().start()
            options = {'headless': True, 'chromium_sandbox': True, 'args': self.args}
            if self.executable:
                options['executable_path'] = self.executable
            self._browser = self._playwright.chromium.launch(**options)
        context = self._browser.new_context(service_workers='block', accept_downloads=False,
                java_script_enabled=True, ignore_https_errors=False,
                viewport={'width': 1280, 'height': 800},
                storage_state=storage_state or None)
        return WarmSession(self._browser, context, identity, session_id)
    def close(self):
        if self._browser is not None:
            self._browser.close()
            self._browser = None
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None


class WarmSession:
    # A reused context. Nothing here is shared between profiles.
    def __init__(self, browser, context, identity, session_id):
        self.browser = browser
        self.context = context
        self.identity = identity
        self.session_id = session_id
        self.closed = False
    def cookies(self):
        return [] if self.closed else self.context.cookies()
    def close(self):
        if self.closed:
            return False
        self.closed = True
        try:
            self.context.close()
        except Exception:
            pass
        return True
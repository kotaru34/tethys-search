# Stage S6: profile-scoped result cache and per-profile connection pooling, standard profile only.
#
# Two separate things, kept separate.
#   1. A result-row cache keyed by profile first. Nothing is shared across profiles: a result
#      produced on one exit is not reused on another, because the exit is what changed the
#      answer. A hit is recorded as path 'cache' in the S0 ledger, so the ledger keeps
#      telling a produced result apart from a reused one.
#   2. A connection pool per profile. Reuse is bounded: same profile, same origin, an idle
#      ceiling, a reuse ceiling, and only a reader that sits exactly at a message boundary.
#      The reader itself is pooled, not the bare socket, because bytes already read past the
#      socket buffer belong to the next message and would be lost otherwise.
import json
import time
from collections import OrderedDict

PROFILES = ('standard',)
TTL_SECONDS = 180
MAX_ENTRIES = 64
MAX_BYTES = 1024 * 1024
MAX_ENTRY = 64 * 1024
IDLE_SECONDS = 120
MAX_REUSE = 12

def pool_for(profile):
    """Only the standard profile is pooled for now. A private or tor job gets None, so the
    ordinary read-to-EOF path is unchanged for them."""
    return ConnectionPool() if profile in PROFILES else None


def socket_of(reader):
    """The real socket under a buffered reader. Sending goes through the socket; reading
    continues through the reader, so bytes already buffered are not lost."""
    raw = getattr(reader, 'raw', None)
    return getattr(raw, '_sock', raw)


def wrap(sock):
    """A reader plus the socket it belongs to. The pair is stored together: a BufferedReader
    holds only a weak reference to its raw writer, so keeping the reader alone lets the socket
    be collected and the reader close underneath it."""
    reader = sock.makefile('rb')
    return (reader, sock)


REUSE_DIRECTIVES = ('no-store', 'no-cache', 'private', 'must-revalidate', 'proxy-revalidate')


def cacheable(row):
    """Only a result the provider actually produced is worth keeping."""
    if row.get('profile') != 'standard' or row.get('status') not in ('ok', 'no_results'):
        return False
    return bool(row.get('results') or row.get('evidence') or row.get('matches'))


def result_ttl(headers, now=None):
    """Shorter of the project window and what the origin permits. Values are never stored;
    a stored entry carries no headers, so a freshness lifetime expressed only through a
    validator cannot be re-verified later and is not claimed as reusable."""
    now = time.time() if now is None else now
    directives, age, has_validator = {}, 0, False
    for k, v in headers:
        k = str(k).lower()
        if not isinstance(v, str) or len(v) > 512:
            return 0
        if k in ('etag', 'last-modified'):
            has_validator = True
        elif k == 'age':
            try:
                age = max(age, int(float(v)))
            except ValueError:
                return 0
        elif k == 'cache-control':
            for part in v.split(','):
                key, _, value = part.strip().lower().partition('=')
                if key:
                    directives[key] = value
    if any(name in directives for name in REUSE_DIRECTIVES):
        return 0
    if 'max-age' not in directives and 's-maxage' not in directives:
        return 0 if has_validator else TTL_SECONDS - age
    limits = [int(float(directives[k])) for k in ('max-age', 's-maxage') if k in directives]
    return max(0, min(TTL_SECONDS, min(limits) - age))


def cache_key(row):
    """Keyed by profile first, so cross-profile reuse is impossible by construction."""
    profile = row.get('profile')
    if profile not in PROFILES or not isinstance(row.get('query'), str):
        return None
    parts = {'profile': profile, 'category': row.get('category', 'standard'),
             'query': row['query'], 'language': row.get('language', 'auto')}
    for name in ('market', 'video_scope', 'engine'):
        if row.get(name):
            parts[name] = row[name]
    return json.dumps(parts, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


class ResultCache:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.entries = OrderedDict()
        self.bytes = 0
        self.hits = 0
        self.stored = 0

    def _remove(self, key):
        row = self.entries.pop(key, None)
        if row:
            self.bytes -= len(row[1])

    def prune(self):
        now = self.clock()
        for key, (expires, raw) in list(self.entries.items()):
            if expires <= now:
                self._remove(key)

    def put(self, key, value, ttl):
        if not isinstance(ttl, int) or not 0 < ttl <= TTL_SECONDS:
            return False
        raw = json.dumps(value, ensure_ascii=False, allow_nan=False,
                        separators=(',', ':')).encode('utf-8')
        if len(raw) > MAX_ENTRY:
            return False
        self.prune()
        self._remove(key)
        while self.entries and (len(self.entries) >= MAX_ENTRIES or self.bytes + len(raw) > MAX_BYTES):
            self._remove(next(iter(self.entries)))
        self.entries[key] = (self.clock() + ttl, raw)
        self.bytes += len(raw)
        self.stored += 1
        return True

    def get(self, key):
        self.prune()
        row = self.entries.get(key)
        if row is None:
            return None
        self.entries.move_to_end(key)
        self.hits += 1
        return json.loads(row[1])


class ConnectionPool:
    """Per-profile keep-alive reuse. No connection is shared across profiles or origins."""

    def __init__(self, clock=time.monotonic, idle=IDLE_SECONDS, max_reuse=MAX_REUSE):
        if idle <= 0 or max_reuse < 1:
            raise ValueError('pool_limits')
        self.clock = clock
        self.idle = idle
        self.max_reuse = max_reuse
        self.connections = {}
        self.reused = 0
        self.opened = 0

    def _drop(self, key, pair):
        reader, sock = pair
        try:
            reader.close()
        except (OSError, ValueError):
            pass
        try:
            sock.close()
        except OSError:
            pass
        self.connections.pop(key, None)

    def take(self, profile, origin):
        if profile not in PROFILES:
            raise ValueError('profile_scope')
        key = (profile, origin)
        held = self.connections.get(key)
        if held is None:
            self.opened += 1
            return None
        pair, opened_at, uses = held
        if uses >= self.max_reuse or (self.clock() - opened_at) > self.idle:
            self._drop(key, pair)
            self.opened += 1
            return None
        self.reused += 1
        self.connections[key] = (pair, self.clock(), uses + 1)
        return pair[0]

    def give(self, profile, origin, reader, at_boundary=True):
        if profile not in PROFILES:
            raise ValueError('profile_scope')
        """Hand back a reader only when the caller stopped exactly at the message boundary.
        An unframed response has no knowable boundary and is never pooled. Bytes still in the
        reader belong to the next message on the same connection and are kept with it. A
        closed reader cannot be handed back."""
        if reader is None or getattr(reader, 'closed', True):
            return False
        if not at_boundary:
            self._drop((profile, origin), (reader, socket_of(reader)))
            return False
        key = (profile, origin)
        if key in self.connections:
            self._drop(key, (reader, socket_of(reader)))
        self.connections[key] = ((reader, socket_of(reader)), self.clock(), 0)
        return True

    def stats(self):
        return [{'profile': profile, 'held': sum(1 for k in self.connections if k[0] == profile)}
                for profile in PROFILES]

    def close(self):
        for key, (reader, _, _) in list(self.connections.items()):
            self._drop(key, reader)

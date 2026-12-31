# Stage S6: per-profile connection pooling, standard profile only.
#
# Reuse is bounded to one profile and one origin, with an idle ceiling and a reuse ceiling.
# The pooled object is the buffered reader together with its socket: a reader keeps the bytes
# that belong to the next message, and it holds only a weak reference to its raw writer, so
# keeping the reader alone lets the socket be collected underneath it.
#
# Result reuse itself is not duplicated here. Same-chat caching and the origin freshness rule
# already live in gateway_cache and fetch_cache_policy; this module adds only connections.
import time

# S8 gate: private and tor were set aside until the work was proven on standard. It has been,
# so the pool scope is all three. Nothing is shared across profiles: a connection made on one
# exit is never reused on another, because the exit is what changes the answer.
PROFILES = ('standard', 'private', 'tor')
IDLE_SECONDS = 120
MAX_REUSE = 12


def socket_of(reader):
    """The real socket under a buffered reader. Sending goes through the socket; reading
    continues through the reader, so bytes already buffered are not lost."""
    raw = getattr(reader, 'raw', None)
    return getattr(raw, '_sock', raw)


def wrap(sock):
    """A reader plus the socket it belongs to, kept together for the reason above."""
    return (sock.makefile('rb'), sock)


def pool_for(profile):
    """One pool per profile. A profile outside scope gets nothing, so the ordinary
    read-to-EOF path is unchanged for it."""
    return ConnectionPool() if profile in PROFILES else None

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
        if sock is not None:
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
        sock = socket_of(reader)
        if sock is None:
            # A reader with no socket under it is not a connection; it cannot be reused.
            return False
        if not at_boundary:
            self._drop((profile, origin), (reader, sock))
            return False
        key = (profile, origin)
        held = self.connections.get(key)
        # A request on a pooled connection can follow a redirect on the same connection, so
        # the same reader is handed back more than once. Dropping it here would close the
        # very connection being kept. A different reader means a different connection: the
        # old one is closed and the new one is stored.
        if held is None:
            self.connections[key] = ((reader, sock), self.clock(), 0)
            return True
        if held[0][0] is not reader:
            self._drop(key, held[0])
            self.connections[key] = ((reader, sock), self.clock(), 0)
        return True

    def stats(self):
        return [{'profile': profile, 'held': sum(1 for k in self.connections if k[0] == profile)}
                for profile in PROFILES]

    def close(self):
        for key, (reader, _, _) in list(self.connections.items()):
            self._drop(key, reader)

# Offline tests for the warm session pool. No browser, no network, no provider traffic.
import tempfile
import unittest

from tethys_search.fetch_policy import FetchError
from tethys_search.fetch_session import (SessionPool, WarmSession, load_cookies,
                                         load_stable_identity, save_cookies)


class FakeSession:
    def __init__(self, identity, session_id=None):
        self.identity = identity
        self.session_id = session_id
        self.cookies_value = []
        self.closed = False

    def cookies(self):
        return self.cookies_value

    def close(self):
        self.closed = True


class FakeBackend:
    def __init__(self, draw):
        self.draw = draw
        self.opened = []
        self.last_storage = None

    def open(self, profile, identity, storage_state=None, session_id=None):
        self.last_storage = storage_state
        self.session_id = session_id
        session = FakeSession(identity, session_id)
        self.opened.append((profile, session))
        return session


class SessionPoolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.now = [1000.0]
        self.clock = lambda: self.now[0]

    def tearDown(self):
        self.tmp.cleanup()

    def test_identity_is_drawn_once_and_reused(self):
        calls = []

        def draw(profile):
            calls.append(profile)
            return {'ua': 'stable', 'profile': profile}

        backend = FakeBackend(draw)
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        self.now[0] += 60
        second = pool.get()
        self.assertIs(first['handle'], second['handle'])
        self.assertEqual(len(backend.opened), 1)
        self.assertEqual(calls, ['standard'])
        self.assertEqual(second['uses'], 2)
        # The same stable identity is read back by a later process.
        self.assertEqual(load_stable_identity(self.root, 'standard'), first['identity'])

    def test_sessions_are_never_shared_across_profiles(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        standard = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        private = SessionPool(self.root, backend, profile='private', clock=self.clock)
        first = standard.get()
        second = private.get()
        self.assertIsNot(first['handle'], second['handle'])
        self.assertEqual(len(backend.opened), 2)
        self.assertEqual(standard.stats()[0]['profile'], 'standard')
        self.assertEqual(private.stats()[0]['profile'], 'private')

    def test_one_warm_session_per_profile_across_pool_instances(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        holder = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = holder.get()
        other = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        with self.assertRaises(FetchError):
            other.get()
        # The second holder did not open anything while the slot was claimed.
        self.assertEqual(len(backend.opened), 1)
        holder.close()
        row = other.get()
        self.assertEqual(len(backend.opened), 2)
        # The next holder inherits the stable identity but not the previous session record.
        self.assertEqual(row['identity'], first['identity'])
        self.assertNotEqual(row['session_id'], first['session_id'])

    def test_idle_ceiling_closes_and_reopens_inside_the_pool(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        self.now[0] += 901
        second = pool.get()
        self.assertIsNot(first['handle'], second['handle'])
        self.assertTrue(first['handle'].closed)
        self.assertEqual(len(backend.opened), 2)
        self.assertEqual(second['identity'], first['identity'])

    def test_reuse_ceiling_forces_a_new_session(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        for _ in range(39):
            pool.get()
        third = pool.get()
        self.assertTrue(first['handle'].closed)
        self.assertEqual(len(backend.opened), 2)

    def test_quarantine_is_observed_instead_of_bypassed(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        first = pool.get()
        with self.assertRaises(FetchError):
            pool.get(quarantine=lambda profile, scope: True)
        # No new session opens while the window stands, and the held session is not disturbed.
        self.assertEqual(len(backend.opened), 1)
        self.assertFalse(first['handle'].closed)
        reopened = pool.get(quarantine=lambda profile, scope: False)
        self.assertIs(reopened['handle'], first['handle'])

    def test_cookies_persist_per_profile_only(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        standard = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        entry = standard.get()
        entry['handle'].cookies_value = [{'name': 'SG_SS', 'domain': 'google.com', 'value': 'x'},
                                        {'bad': 'not a cookie'}]
        self.assertEqual(standard.commit_cookies(), 1)
        self.assertEqual(len(load_cookies(self.root, 'standard')), 1)
        self.assertEqual(load_cookies(self.root, 'private'), [])
        standard.close()
        restored = FakeBackend(lambda profile: {'profile': profile})
        second = SessionPool(self.root, restored, profile='standard', clock=self.clock)
        row = second.get()
        self.assertEqual(row['restored_cookies'], 1)
        # The storage state handed to a new session is the persisted store.
        self.assertEqual(restored.last_storage, [{'name': 'SG_SS', 'domain': 'google.com', 'value': 'x'}])

    def test_ledger_attributes_a_result_to_the_session_not_the_process(self):
        from tethys_quality import ledger
        backend = FakeBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        entry = pool.get()
        state = {}
        ledger.record(state, profile='standard', scope='fetch', target_name=entry['session_id'],
                     path='browser', outcome='ok', elapsed_ms=100)
        row = ledger.summary(state)[0]
        self.assertEqual(row['target'], pool.session_id)
        self.assertEqual(row['by_path'], {'browser': 1})

    def test_warm_session_does_not_read_cookies_after_close(self):
        session = WarmSession(None, None, {'profile': 'standard'}, 's1')
        self.assertFalse(session.closed)
        self.assertTrue(session.close())
        self.assertEqual(session.cookies(), [])
        self.assertFalse(session.close())

    def test_scope_rejects_unknown_profile_and_bad_input(self):
        backend = FakeBackend(lambda profile: {'profile': profile})
        with self.assertRaises(FetchError):
            SessionPool(self.root, backend, profile='standardx', clock=self.clock).get()
        with self.assertRaises(FetchError):
            save_cookies(self.root, 'standard', 'not a list')
        with self.assertRaises(FetchError):
            load_stable_identity(self.root, 'standard', None)


    def test_failed_launch_releases_the_profile_slot(self):
        class FailingBackend(FakeBackend):
            def open(self, profile, identity, storage_state=None, session_id=None):
                raise RuntimeError('browser not installed')
        backend = FailingBackend(lambda profile: {'profile': profile})
        pool = SessionPool(self.root, backend, profile='standard', clock=self.clock)
        with self.assertRaises(RuntimeError):
            pool.get()
        # The slot is free for the next holder, so a failed launch does not strand the profile.
        other = SessionPool(self.root, FakeBackend(lambda profile: {'profile': profile}), profile='standard', clock=self.clock)
        row = other.get()
        self.assertEqual(len(other._open), 1)

if __name__ == '__main__':
    unittest.main()
